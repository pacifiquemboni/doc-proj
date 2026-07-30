import {
  BadRequestException,
  Injectable,
  NotFoundException,
} from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { Lease } from './entities/lease.entity';
import { CreateLeaseDto } from './dto/create-lease.dto';
import { UpdateLeaseDto } from './dto/update-lease.dto';
import { QueryLeasesDto } from './dto/query-leases.dto';
import { RenewLeaseDto } from './dto/renew-lease.dto';
import { User } from '../users/entities/user.entity';
import { LeaseStatus, OrgUserRole, UnitStatus } from '../common/enums';
import { SortOrder } from '../common/dto/pagination-query.dto';
import { Unit } from '../units/entities/unit.entity';

@Injectable()
export class LeasesService {
  constructor(
    @InjectRepository(Lease)
    private readonly leaseRepo: Repository<Lease>,
    @InjectRepository(Unit)
    private readonly unitRepo: Repository<Unit>,
  ) {}

  async create(orgId: number, dto: CreateLeaseDto, user: User): Promise<Lease> {
    const unit = await this.unitRepo.findOne({
      where: { id: dto.unitId, organizationId: orgId },
    });
    if (!unit) throw new NotFoundException('Unit not found in this organization');
    if (unit.status === UnitStatus.OCCUPIED) {
      throw new BadRequestException('Unit is already occupied');
    }

    const lease = this.leaseRepo.create({
      ...dto,
      organizationId: orgId,
      createdById: user.id,
      status: dto.status ?? LeaseStatus.ACTIVE,
    });
    const saved = await this.leaseRepo.save(lease);

    // Mark unit as occupied when lease becomes active
    if (saved.status === LeaseStatus.ACTIVE) {
      unit.status = UnitStatus.OCCUPIED;
      await this.unitRepo.save(unit);
    }

    return saved;
  }

  async findAll(orgId: number, query: QueryLeasesDto, requestingUser: User) {
    const {
      page = 1,
      limit = 20,
      search,
      status,
      paymentFrequency,
      tenantId,
      unitId,
      propertyId,
      startDateFrom,
      startDateTo,
      endDateFrom,
      endDateTo,
      sortBy = 'createdAt',
      sortOrder = SortOrder.DESC,
    } = query;

    const role = requestingUser.organizationUsers?.find((ou) => ou.organizationId === orgId)?.role;

    const qb = this.leaseRepo
      .createQueryBuilder('lease')
      .leftJoinAndSelect('lease.tenant', 'tenant')
      .leftJoinAndSelect('lease.unit', 'unit')
      .leftJoinAndSelect('unit.property', 'property')
      .where('lease.organizationId = :orgId', { orgId })
      .skip((page - 1) * limit)
      .take(limit)
      .orderBy(`lease.${sortBy}`, sortOrder);

    // Tenants can only see their own leases
    if (role === OrgUserRole.TENANT) {
      qb.andWhere('lease.tenantId = :tenantId', { tenantId: requestingUser.id });
    } else {
      if (tenantId) qb.andWhere('lease.tenantId = :tenantId', { tenantId });
    }

    if (status) qb.andWhere('lease.status = :status', { status });
    if (paymentFrequency) qb.andWhere('lease.paymentFrequency = :paymentFrequency', { paymentFrequency });
    if (unitId) qb.andWhere('lease.unitId = :unitId', { unitId });
    if (propertyId) qb.andWhere('unit.propertyId = :propertyId', { propertyId });
    if (startDateFrom) qb.andWhere('lease.startDate >= :startDateFrom', { startDateFrom });
    if (startDateTo) qb.andWhere('lease.startDate <= :startDateTo', { startDateTo });
    if (endDateFrom) qb.andWhere('lease.endDate >= :endDateFrom', { endDateFrom });
    if (endDateTo) qb.andWhere('lease.endDate <= :endDateTo', { endDateTo });

    if (search) {
      qb.andWhere(
        '(tenant.name ILIKE :search OR tenant.email ILIKE :search OR unit.unitNumber ILIKE :search)',
        { search: `%${search}%` },
      );
    }

    const [items, total] = await qb.getManyAndCount();
    return { data: items, total, page, limit };
  }

  async findOne(orgId: number, leaseId: number): Promise<Lease> {
    const lease = await this.leaseRepo.findOne({
      where: { id: leaseId, organizationId: orgId },
      relations: ['tenant', 'unit', 'unit.property', 'createdBy'],
    });
    if (!lease) throw new NotFoundException('Lease not found');
    return lease;
  }

  async update(orgId: number, leaseId: number, dto: UpdateLeaseDto): Promise<Lease> {
    const lease = await this.findOne(orgId, leaseId);
    Object.assign(lease, dto);
    return this.leaseRepo.save(lease);
  }

  async terminate(orgId: number, leaseId: number): Promise<Lease> {
    const lease = await this.findOne(orgId, leaseId);
    if (lease.status === LeaseStatus.TERMINATED) {
      throw new BadRequestException('Lease is already terminated');
    }
    lease.status = LeaseStatus.TERMINATED;
    const saved = await this.leaseRepo.save(lease);

    const unit = await this.unitRepo.findOne({ where: { id: lease.unitId } });
    if (unit) {
      unit.status = UnitStatus.VACANT;
      await this.unitRepo.save(unit);
    }
    return saved;
  }

  async renew(orgId: number, leaseId: number, dto: RenewLeaseDto): Promise<Lease> {
    const lease = await this.findOne(orgId, leaseId);
    if (lease.status === LeaseStatus.TERMINATED) {
      throw new BadRequestException('Cannot renew a terminated lease');
    }
    lease.endDate = dto.newEndDate;
    if (dto.rentAmount !== undefined) lease.rentAmount = dto.rentAmount;
    lease.status = LeaseStatus.ACTIVE;
    return this.leaseRepo.save(lease);
  }

  /**
   * Activates a lease once its document has been fully signed and occupies
   * the unit. Idempotent — a lease already ACTIVE/TERMINATED is left alone.
   */
  async activate(leaseId: number): Promise<Lease> {
    const lease = await this.leaseRepo.findOne({ where: { id: leaseId } });
    if (!lease) throw new NotFoundException('Lease not found');
    if (lease.status !== LeaseStatus.PENDING) return lease;

    lease.status = LeaseStatus.ACTIVE;
    const saved = await this.leaseRepo.save(lease);

    const unit = await this.unitRepo.findOne({ where: { id: lease.unitId } });
    if (unit && unit.status !== UnitStatus.OCCUPIED) {
      unit.status = UnitStatus.OCCUPIED;
      await this.unitRepo.save(unit);
    }
    return saved;
  }

  async findExpiringLeases(orgId: number, withinDays: number): Promise<Lease[]> {
    const futureDate = new Date();
    futureDate.setDate(futureDate.getDate() + withinDays);
    return this.leaseRepo
      .createQueryBuilder('lease')
      .leftJoinAndSelect('lease.tenant', 'tenant')
      .leftJoinAndSelect('lease.unit', 'unit')
      .where('lease.organizationId = :orgId', { orgId })
      .andWhere('lease.status = :status', { status: LeaseStatus.ACTIVE })
      .andWhere('lease.endDate <= :futureDate', { futureDate: futureDate.toISOString().split('T')[0] })
      .getMany();
  }
}

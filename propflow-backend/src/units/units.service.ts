import { Injectable, NotFoundException } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { Unit } from './entities/unit.entity';
import { Organization } from '../organization/entities/organization.entity';
import { Property } from '../properties/entities/property.entity';
import { CreateUnitDto } from './dto/create-unit.dto';
import { UpdateUnitDto } from './dto/update-unit.dto';
import { QueryUnitsDto } from './dto/query-units.dto';
import { SortOrder } from '../common/dto/pagination-query.dto';
import { LeaseStatus } from '../common/enums';

@Injectable()
export class UnitsService {
  constructor(
    @InjectRepository(Unit)
    private readonly unitRepo: Repository<Unit>,
    @InjectRepository(Organization)
    private readonly orgRepo: Repository<Organization>,
    @InjectRepository(Property)
    private readonly propertyRepo: Repository<Property>,
  ) {}

  async create(orgId: number, propertyId: number, dto: CreateUnitDto): Promise<Unit> {
    const unit = this.unitRepo.create({ ...dto, propertyId, organizationId: orgId });
    return this.unitRepo.save(unit);
  }

  async findAll(orgId: number, query: QueryUnitsDto, propertyId?: number) {
    const {
      page = 1,
      limit = 20,
      search,
      status,
      unitCategoryId,
      minRent,
      maxRent,
      sortBy = 'createdAt',
      sortOrder = SortOrder.DESC,
    } = query;

    const qb = this.unitRepo
      .createQueryBuilder('unit')
      .leftJoinAndSelect('unit.property', 'property')
      .leftJoinAndSelect('unit.unitCategory', 'unitCategory')
      .where('unit.organizationId = :orgId', { orgId })
      .skip((page - 1) * limit)
      .take(limit)
      .orderBy(`unit.${sortBy}`, sortOrder);

    if (propertyId) qb.andWhere('unit.propertyId = :propertyId', { propertyId });
    else if (query.propertyId) qb.andWhere('unit.propertyId = :propertyId', { propertyId: query.propertyId });

    if (search) {
      qb.andWhere(
        '(unit.unitNumber ILIKE :search OR unit.description ILIKE :search OR unit.floor ILIKE :search)',
        { search: `%${search}%` },
      );
    }
    if (status) qb.andWhere('unit.status = :status', { status });
    if (unitCategoryId) qb.andWhere('unit.unitCategoryId = :unitCategoryId', { unitCategoryId });
    if (minRent !== undefined) qb.andWhere('unit.baseRent >= :minRent', { minRent });
    if (maxRent !== undefined) qb.andWhere('unit.baseRent <= :maxRent', { maxRent });

    const [items, total] = await qb.getManyAndCount();
    return { data: items, total, page, limit };
  }

  async findOne(orgId: number, unitId: number): Promise<Unit> {
    const unit = await this.unitRepo.findOne({
      where: { id: unitId, organizationId: orgId },
      relations: ['property', 'unitCategory'],
    });
    if (!unit) throw new NotFoundException('Unit not found');
    return unit;
  }

  async findOneByProperty(orgId: number, propertyId: number, unitId: number): Promise<Unit> {
    const unit = await this.unitRepo.findOne({
      where: { id: unitId, propertyId, organizationId: orgId },
      relations: ['property', 'unitCategory'],
    });
    if (!unit) throw new NotFoundException('Unit not found');
    return unit;
  }

  async update(orgId: number, propertyId: number, unitId: number, dto: UpdateUnitDto): Promise<Unit> {
    const unit = await this.findOneByProperty(orgId, propertyId, unitId);
    Object.assign(unit, dto);
    return this.unitRepo.save(unit);
  }

  async remove(orgId: number, propertyId: number, unitId: number): Promise<void> {
    const unit = await this.findOneByProperty(orgId, propertyId, unitId);
    await this.unitRepo.remove(unit);
  }

  async findMyUnits(orgId: number, userId: number) {
    const units = await this.unitRepo
      .createQueryBuilder('unit')
      .innerJoinAndSelect(
        'unit.leases',
        'lease',
        'lease.tenantId = :userId AND lease.status IN (:...statuses)',
        { userId, statuses: [LeaseStatus.ACTIVE, LeaseStatus.PENDING] },
      )
      .leftJoinAndSelect('unit.property', 'property')
      .leftJoinAndSelect('unit.unitCategory', 'unitCategory')
      .where('unit.organizationId = :orgId', { orgId })
      .getMany();
    return { data: units };
  }

  async generateUnitNumber(
    orgId: number,
    propertyId: number,
  ): Promise<{ unitNumber: string }> {
    const [org, property] = await Promise.all([
      this.orgRepo.findOne({ where: { id: orgId } }),
      this.propertyRepo.findOne({ where: { id: propertyId, organizationId: orgId } }),
    ]);
    if (!org) throw new NotFoundException('Organization not found');
    if (!property) throw new NotFoundException('Property not found');

    const initials = (name: string) =>
      name
        .split(/\s+/)
        .filter(Boolean)
        .map((w) => w[0].toUpperCase())
        .join('');

    // Format: {ORG_INITIALS}-{PROP_INITIALS}-NNN  e.g. AP-DN-001
    const prefix = `${initials(org.name)}-${initials(property.name)}`;

    // Find the highest existing counter for this prefix scoped to the property
    const existing = await this.unitRepo
      .createQueryBuilder('unit')
      .select('unit.unitNumber', 'unitNumber')
      .where('unit.propertyId = :propertyId', { propertyId })
      .andWhere('unit.unitNumber LIKE :pattern', { pattern: `${prefix}-%` })
      .getRawMany<{ unitNumber: string }>();

    let max = 0;
    for (const { unitNumber } of existing) {
      const num = parseInt(unitNumber.slice(prefix.length + 1), 10);
      if (!isNaN(num) && num > max) max = num;
    }

    return { unitNumber: `${prefix}-${String(max + 1).padStart(3, '0')}` };
  }
}

import {
  BadRequestException,
  Injectable,
  NotFoundException,
} from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { MaintenanceRequest } from './entities/maintenance-request.entity';
import { Unit } from '../units/entities/unit.entity';
import { CreateMaintenanceDto } from './dto/create-maintenance.dto';
import { UpdateMaintenanceDto } from './dto/update-maintenance.dto';
import { QueryMaintenanceDto } from './dto/query-maintenance.dto';
import { AssignMaintenanceDto } from './dto/assign-maintenance.dto';
import { UpdateStatusDto } from './dto/update-status.dto';
import { User } from '../users/entities/user.entity';
import { MaintenancePriority, MaintenanceStatus, OrgUserRole } from '../common/enums';
import { SortOrder } from '../common/dto/pagination-query.dto';

@Injectable()
export class MaintenanceService {
  constructor(
    @InjectRepository(MaintenanceRequest)
    private readonly maintenanceRepo: Repository<MaintenanceRequest>,
    @InjectRepository(Unit)
    private readonly unitRepo: Repository<Unit>,
  ) {}

  async create(orgId: number, dto: CreateMaintenanceDto, user: User): Promise<MaintenanceRequest> {
    const unit = await this.unitRepo.findOne({
      where: { id: dto.unitId, organizationId: orgId },
    });
    if (!unit) throw new NotFoundException('Unit not found in this organization');

    const request = this.maintenanceRepo.create({
      ...dto,
      organizationId: orgId,
      propertyId: unit.propertyId,
      requestedById: user.id,
      priority: dto.priority,
    });
    return this.maintenanceRepo.save(request);
  }

  async findAll(orgId: number, query: QueryMaintenanceDto, requestingUser: User) {
    const {
      page = 1,
      limit = 20,
      search,
      status,
      priority,
      unitId,
      propertyId,
      assignedToId,
      requestedById,
      dateFrom,
      dateTo,
      sortBy = 'createdAt',
      sortOrder = SortOrder.DESC,
    } = query;

    const role = requestingUser.organizationUsers?.find((ou) => ou.organizationId === orgId)?.role;

    const qb = this.maintenanceRepo
      .createQueryBuilder('mr')
      .leftJoinAndSelect('mr.unit', 'unit')
      .leftJoinAndSelect('mr.property', 'property')
      .leftJoinAndSelect('mr.requestedBy', 'requestedBy')
      .leftJoinAndSelect('mr.assignedTo', 'assignedTo')
      .where('mr.organizationId = :orgId', { orgId })
      .skip((page - 1) * limit)
      .take(limit)
      .orderBy(`mr.${sortBy}`, sortOrder);

    // Maintenance staff: only see their own assigned tasks
    if (role === OrgUserRole.MAINTENANCE) {
      qb.andWhere('mr.assignedToId = :userId', { userId: requestingUser.id });
    } else if (role === OrgUserRole.TENANT) {
      qb.andWhere('mr.requestedById = :userId', { userId: requestingUser.id });
    } else {
      if (assignedToId) qb.andWhere('mr.assignedToId = :assignedToId', { assignedToId });
      if (requestedById) qb.andWhere('mr.requestedById = :requestedById', { requestedById });
    }

    if (status) qb.andWhere('mr.status = :status', { status });
    if (priority) qb.andWhere('mr.priority = :priority', { priority });
    if (unitId) qb.andWhere('mr.unitId = :unitId', { unitId });
    if (propertyId) qb.andWhere('mr.propertyId = :propertyId', { propertyId });
    if (dateFrom) qb.andWhere('mr.createdAt >= :dateFrom', { dateFrom });
    if (dateTo) qb.andWhere('mr.createdAt <= :dateTo', { dateTo });

    if (search) {
      qb.andWhere(
        '(mr.title ILIKE :search OR mr.description ILIKE :search OR unit.unitNumber ILIKE :search)',
        { search: `%${search}%` },
      );
    }

    const [items, total] = await qb.getManyAndCount();
    return { data: items, total, page, limit };
  }

  async findOne(orgId: number, requestId: number): Promise<MaintenanceRequest> {
    const request = await this.maintenanceRepo.findOne({
      where: { id: requestId, organizationId: orgId },
      relations: ['unit', 'property', 'requestedBy', 'assignedTo'],
    });
    if (!request) throw new NotFoundException('Maintenance request not found');
    return request;
  }

  async update(orgId: number, requestId: number, dto: UpdateMaintenanceDto): Promise<MaintenanceRequest> {
    const request = await this.findOne(orgId, requestId);
    Object.assign(request, dto);
    if (dto.status === MaintenanceStatus.COMPLETED && !request.completedAt) {
      request.completedAt = new Date();
    }
    return this.maintenanceRepo.save(request);
  }

  async assign(orgId: number, requestId: number, dto: AssignMaintenanceDto): Promise<MaintenanceRequest> {
    const request = await this.findOne(orgId, requestId);
    request.assignedToId = dto.assignedToId;
    if (request.status === MaintenanceStatus.PENDING) {
      request.status = MaintenanceStatus.IN_PROGRESS;
    }
    return this.maintenanceRepo.save(request);
  }

  async updateStatus(orgId: number, requestId: number, dto: UpdateStatusDto): Promise<MaintenanceRequest> {
    const request = await this.findOne(orgId, requestId);
    request.status = dto.status;
    if (dto.notes) request.notes = dto.notes;
    if (dto.status === MaintenanceStatus.COMPLETED) {
      request.completedAt = new Date();
    }
    return this.maintenanceRepo.save(request);
  }
}

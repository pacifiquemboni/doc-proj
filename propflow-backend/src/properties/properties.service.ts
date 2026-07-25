import {
  ForbiddenException,
  Injectable,
  NotFoundException,
} from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { ILike, Repository } from 'typeorm';
import { Property } from './entities/property.entity';
import { CreatePropertyDto } from './dto/create-property.dto';
import { UpdatePropertyDto } from './dto/update-property.dto';
import { QueryPropertiesDto, PropertySortBy } from './dto/query-properties.dto';
import { User } from '../users/entities/user.entity';
import { OrgUserRole, PropertyStatus } from '../common/enums';
import { SortOrder } from '../common/dto/pagination-query.dto';
import { buildMeta } from '../common/helpers/paginate';

@Injectable()
export class PropertiesService {
  constructor(
    @InjectRepository(Property)
    private readonly propertyRepo: Repository<Property>,
  ) {}

  async create(orgId: number, dto: CreatePropertyDto, user: User): Promise<Property> {
    const property = this.propertyRepo.create({
      ...dto,
      organizationId: orgId,
      createdById: user.id,
    });
    return this.propertyRepo.save(property);
  }

  async findAll(orgId: number, query: QueryPropertiesDto, user: User) {
    const {
      page = 1,
      limit = 20,
      search,
      status,
      propertyType,
      leasingModel,
      sortBy = PropertySortBy.CREATED_AT,
      sortOrder = SortOrder.DESC,
    } = query;

    const sortColumn: Record<PropertySortBy, string> = {
      [PropertySortBy.NAME]: 'property.name',
      [PropertySortBy.CITY]: 'property.city',
      [PropertySortBy.PROPERTY_TYPE]: 'property.propertyType',
      [PropertySortBy.LEASING_MODEL]: 'property.leasingModel',
      [PropertySortBy.STATUS]: 'property.status',
      [PropertySortBy.CREATED_AT]: 'property.createdAt',
    };

    const qb = this.propertyRepo
      .createQueryBuilder('property')
      .where('property.organizationId = :orgId', { orgId })
      .loadRelationCountAndMap('property.unitCount', 'property.units')
      .orderBy(sortColumn[sortBy] ?? 'property.createdAt', sortOrder);

    if (search) {
      qb.andWhere(
        '(property.name ILIKE :search OR property.address ILIKE :search OR property.city ILIKE :search)',
        { search: `%${search}%` },
      );
    }
    if (status) qb.andWhere('property.status = :status', { status });
    if (propertyType) qb.andWhere('property.propertyType = :propertyType', { propertyType });
    if (leasingModel) qb.andWhere('property.leasingModel = :leasingModel', { leasingModel });

    const [data, total] = await qb
      .skip((page - 1) * limit)
      .take(limit)
      .getManyAndCount();

    return { data, meta: buildMeta(total, page, limit) };
  }

  async findOne(orgId: number, propertyId: number): Promise<Property> {
    const property = await this.propertyRepo.findOne({
      where: { id: propertyId, organizationId: orgId },
      relations: ['createdBy'],
    });
    if (!property) throw new NotFoundException('Property not found');
    return property;
  }

  async update(orgId: number, propertyId: number, dto: UpdatePropertyDto): Promise<Property> {
    const property = await this.findOne(orgId, propertyId);
    Object.assign(property, dto);
    return this.propertyRepo.save(property);
  }

  async remove(orgId: number, propertyId: number, user: User): Promise<void> {
    const role = user.organizationUsers?.find((ou) => ou.organizationId === orgId)?.role;
    if (role !== OrgUserRole.OWNER) {
      throw new ForbiddenException('Only the organization owner can delete properties');
    }
    const property = await this.findOne(orgId, propertyId);
    await this.propertyRepo.remove(property);
  }

  async setStatus(orgId: number, propertyId: number, status: PropertyStatus): Promise<Property> {
    const property = await this.findOne(orgId, propertyId);
    property.status = status;
    return this.propertyRepo.save(property);
  }
}

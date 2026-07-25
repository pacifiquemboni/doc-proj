import { Injectable, NotFoundException } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { User } from './entities/user.entity';
import { OrgUserStatus } from '../common/enums';
import { QueryUsersDto, UserSortBy } from './dto/query-users.dto';
import { buildMeta, Paginated } from '../common/helpers/paginate';
import { SortOrder } from '../common/dto/pagination-query.dto';

// Fields safe to return on any user — never exposes passwordHash
const SAFE_USER_FIELDS: string[] = [
  'user.id',
  'user.uuid',
  'user.name',
  'user.email',
  'user.phone',
  'user.isActive',
  'user.emailVerified',
  'user.systemRole',
  'user.createdAt',
  'user.updatedAt',
];

@Injectable()
export class UsersService {
  constructor(
    @InjectRepository(User)
    private readonly userRepo: Repository<User>,
  ) {}

  async findByUuid(uuid: string): Promise<User> {
    const user = await this.userRepo.findOne({ where: { uuid } });
    if (!user) throw new NotFoundException('User not found');
    return user;
  }

  async findById(id: number): Promise<User> {
    const user = await this.userRepo.findOne({ where: { id } });
    if (!user) throw new NotFoundException('User not found');
    return user;
  }

  // ── Super admin: all users across the system ───────────────────────────────
  async findAll(query: QueryUsersDto): Promise<Paginated<Partial<User>>> {
    const {
      page = 1,
      limit = 20,
      search,
      systemRole,
      orgRole,
      organizationId,
      isActive,
      dateFrom,
      dateTo,
      sortBy = UserSortBy.CREATED_AT,
      sortOrder = SortOrder.DESC,
    } = query;

    const qb = this.userRepo
      .createQueryBuilder('user')
      .select(SAFE_USER_FIELDS)
      .leftJoinAndSelect('user.organizationUsers', 'ou')
      .leftJoinAndSelect('ou.organization', 'org');

    if (search) {
      qb.andWhere('(user.name ILIKE :search OR user.email ILIKE :search)', {
        search: `%${search}%`,
      });
    }
    if (systemRole) {
      qb.andWhere('user.systemRole = :systemRole', { systemRole });
    }
    if (isActive !== undefined) {
      qb.andWhere('user.isActive = :isActive', { isActive });
    }
    if (dateFrom) {
      qb.andWhere('user.createdAt >= :dateFrom', {
        dateFrom: new Date(dateFrom),
      });
    }
    if (dateTo) {
      qb.andWhere('user.createdAt <= :dateTo', {
        dateTo: new Date(new Date(dateTo).setHours(23, 59, 59, 999)),
      });
    }
    // Org-scoped filters narrow via EXISTS subquery to avoid row duplication
    if (orgRole || organizationId) {
      const sub = this.userRepo.manager
        .createQueryBuilder()
        .select('1')
        .from('organization_users', 'f')
        .where('f.userId = user.id');

      if (orgRole) sub.andWhere('f.role = :orgRole', { orgRole });
      if (organizationId) {
        sub.andWhere('f.organizationId = :organizationId', { organizationId });
      }

      qb.andWhere(`EXISTS (${sub.getQuery()})`, sub.getParameters());
    }

    const sortColumn: Record<UserSortBy, string> = {
      [UserSortBy.NAME]: 'user.name',
      [UserSortBy.EMAIL]: 'user.email',
      [UserSortBy.CREATED_AT]: 'user.createdAt',
      [UserSortBy.IS_ACTIVE]: 'user.isActive',
      [UserSortBy.SYSTEM_ROLE]: 'user.systemRole',
    };
    qb.orderBy(sortColumn[sortBy] ?? 'user.createdAt', sortOrder);

    // Count uses a separate query so joins don't inflate the total
    const total = await qb.getCount();
    const data = await qb
      .skip((page - 1) * limit)
      .take(limit)
      .getMany();

    return {
      data: data.map(this.stripSensitive),
      meta: buildMeta(total, page, limit),
    };
  }

  // ── Org admin: users scoped to one org ────────────────────────────────────
  async findByOrg(
    orgId: number,
    query: QueryUsersDto,
  ): Promise<Paginated<Partial<User>>> {
    const {
      page = 1,
      limit = 20,
      search,
      orgRole,
      isActive,
      dateFrom,
      dateTo,
      sortBy = UserSortBy.CREATED_AT,
      sortOrder = SortOrder.DESC,
    } = query;

    const qb = this.userRepo
      .createQueryBuilder('user')
      .select(SAFE_USER_FIELDS)
      .innerJoin('user.organizationUsers', 'ou', 'ou.organizationId = :orgId', {
        orgId,
      })
      .addSelect(['ou.role', 'ou.status', 'ou.joinedAt']);

    if (search) {
      qb.andWhere('(user.name ILIKE :search OR user.email ILIKE :search)', {
        search: `%${search}%`,
      });
    }
    if (orgRole) {
      qb.andWhere('ou.role = :orgRole', { orgRole });
    }
    if (isActive !== undefined) {
      qb.andWhere('user.isActive = :isActive', { isActive });
    }
    if (dateFrom) {
      qb.andWhere('user.createdAt >= :dateFrom', {
        dateFrom: new Date(dateFrom),
      });
    }
    if (dateTo) {
      qb.andWhere('user.createdAt <= :dateTo', {
        dateTo: new Date(new Date(dateTo).setHours(23, 59, 59, 999)),
      });
    }

    const sortColumn: Record<UserSortBy, string> = {
      [UserSortBy.NAME]: 'user.name',
      [UserSortBy.EMAIL]: 'user.email',
      [UserSortBy.CREATED_AT]: 'user.createdAt',
      [UserSortBy.IS_ACTIVE]: 'user.isActive',
      [UserSortBy.SYSTEM_ROLE]: 'user.systemRole',
    };
    qb.orderBy(sortColumn[sortBy] ?? 'user.createdAt', sortOrder);

    const total = await qb.getCount();
    const data = await qb
      .skip((page - 1) * limit)
      .take(limit)
      .getMany();

    return {
      data: data.map(this.stripSensitive),
      meta: buildMeta(total, page, limit),
    };
  }

  // ── Current user: their org memberships ───────────────────────────────────
  async getOrganizations(userId: number) {
    const user = await this.userRepo.findOne({
      where: { id: userId },
      relations: ['organizationUsers', 'organizationUsers.organization'],
    });
    if (!user) throw new NotFoundException('User not found');

    return (user.organizationUsers ?? [])
      .filter((ou) => ou.status === OrgUserStatus.ACTIVE)
      .map((ou) => ({
        id: ou.organizationId,
        name: ou.organization?.name ?? null,
        type: ou.organization?.type ?? null,
        orgStatus: ou.organization?.status ?? null,
        role: ou.role,
        memberStatus: ou.status,
        joinedAt: ou.joinedAt,
      }));
  }

  private stripSensitive(this: void, user: User): Partial<User> {
    // eslint-disable-next-line @typescript-eslint/no-unused-vars
    const { passwordHash, refreshTokens, passwordResetTokens, ...safe } = user;
    return safe;
  }
}

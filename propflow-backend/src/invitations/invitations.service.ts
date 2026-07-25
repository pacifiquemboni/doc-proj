import {
  BadRequestException,
  ForbiddenException,
  Injectable,
  NotFoundException,
} from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import * as crypto from 'crypto';
import { Invitation } from '../auth/entities/invitation.entity';
import { User } from '../users/entities/user.entity';
import {
  InvitationStatus,
  OrgUserRole,
  OrgUserStatus,
  SystemRole,
} from '../common/enums';
import { MailService } from '../mail/mail.service';
import { buildMeta, Paginated } from '../common/helpers/paginate';
import { SortOrder } from '../common/dto/pagination-query.dto';
import {
  QueryAllInvitationsDto,
  InvitationSortBy,
} from './dto/query-all-invitations.dto';

@Injectable()
export class InvitationsService {
  constructor(
    @InjectRepository(Invitation)
    private readonly invitationRepo: Repository<Invitation>,
    @InjectRepository(User)
    private readonly userRepo: Repository<User>,
    private readonly mailService: MailService,
  ) {}

  // ── Preview invitation by token (public — no auth) ────────────────────────
  async preview(token: string) {
    const invitation = await this.invitationRepo.findOne({
      where: { token },
      relations: ['organization', 'createdBy'],
    });

    if (!invitation)
      throw new NotFoundException('Invitation not found or already used');

    const now = new Date();
    const isExpired =
      invitation.status === InvitationStatus.EXPIRED ||
      invitation.expiresAt < now;
    const isAccepted = invitation.status === InvitationStatus.ACCEPTED;

    // Check if the invitee already has an account
    const existingUser = await this.userRepo.findOne({
      where: { email: invitation.email },
      select: ['id'],
    });

    const daysLeft = Math.max(
      0,
      Math.ceil(
        (invitation.expiresAt.getTime() - now.getTime()) /
          (1000 * 60 * 60 * 24),
      ),
    );

    return {
      token: invitation.token,
      email: this.maskEmail(invitation.email),
      orgName: invitation.organization.name,
      orgType: invitation.organization.type,
      role: invitation.role,
      roleDescription: ROLE_DESCRIPTIONS[invitation.role],
      inviterName: invitation.createdBy?.name ?? null,
      expiresAt: invitation.expiresAt,
      expiresInDays: daysLeft,
      status: invitation.status,
      isExpired,
      isAccepted,
      userExists: !!existingUser,
      requiresAccountCreation: !existingUser,
    };
  }

  private maskEmail(email: string): string {
    const [local, domain] = email.split('@');
    const visible = local.slice(0, Math.min(3, local.length));
    return `${visible}${'*'.repeat(Math.max(1, local.length - 3))}@${domain}`;
  }

  // ── List invitations ───────────────────────────────────────────────────────
  // Super admin → all orgs (optionally filtered by orgId)
  // Org OWNER/MANAGER → only their orgs
  async findAll(
    query: QueryAllInvitationsDto,
    requestedBy: User,
  ): Promise<Paginated<Invitation>> {
    const {
      page = 1,
      limit = 20,
      search,
      organizationId,
      status,
      role,
      dateFrom,
      dateTo,
      sortBy = InvitationSortBy.CREATED_AT,
      sortOrder = SortOrder.DESC,
    } = query;

    const isAdmin = requestedBy.systemRole === SystemRole.SUPER_ADMIN;

    const qb = this.invitationRepo
      .createQueryBuilder('inv')
      .leftJoinAndSelect('inv.organization', 'org')
      .leftJoinAndSelect('inv.createdBy', 'createdBy');

    // Scope to orgs the user manages when not super admin
    if (!isAdmin) {
      const managedOrgIds = (requestedBy.organizationUsers ?? [])
        .filter(
          (ou) =>
            ou.status === OrgUserStatus.ACTIVE &&
            (ou.role === OrgUserRole.OWNER || ou.role === OrgUserRole.MANAGER),
        )
        .map((ou) => ou.organizationId);

      if (managedOrgIds.length === 0) {
        return { data: [], meta: buildMeta(0, page, limit) };
      }

      qb.andWhere('inv.organizationId IN (:...managedOrgIds)', {
        managedOrgIds,
      });

      // Org admin can further narrow by a specific org they manage
      if (organizationId) {
        if (!managedOrgIds.includes(organizationId)) {
          throw new ForbiddenException('You do not manage this organization');
        }
        qb.andWhere('inv.organizationId = :organizationId', { organizationId });
      }
    } else if (organizationId) {
      qb.andWhere('inv.organizationId = :organizationId', { organizationId });
    }

    if (search) {
      qb.andWhere('inv.email ILIKE :search', { search: `%${search}%` });
    }
    if (status) {
      qb.andWhere('inv.status = :status', { status });
    }
    if (role) {
      qb.andWhere('inv.role = :role', { role });
    }
    if (dateFrom) {
      qb.andWhere('inv.createdAt >= :dateFrom', {
        dateFrom: new Date(dateFrom),
      });
    }
    if (dateTo) {
      qb.andWhere('inv.createdAt <= :dateTo', {
        dateTo: new Date(new Date(dateTo).setHours(23, 59, 59, 999)),
      });
    }

    const sortColumn: Record<InvitationSortBy, string> = {
      [InvitationSortBy.EMAIL]: 'inv.email',
      [InvitationSortBy.ROLE]: 'inv.role',
      [InvitationSortBy.STATUS]: 'inv.status',
      [InvitationSortBy.CREATED_AT]: 'inv.createdAt',
      [InvitationSortBy.EXPIRES_AT]: 'inv.expiresAt',
    };
    qb.orderBy(sortColumn[sortBy] ?? 'inv.createdAt', sortOrder);

    const [data, total] = await qb
      .skip((page - 1) * limit)
      .take(limit)
      .getManyAndCount();

    return { data, meta: buildMeta(total, page, limit) };
  }

  // ── My-org invitations (OWNER / MANAGER self-service) ─────────────────────
  // Always scoped to orgs where the caller is an active OWNER or MANAGER.
  // Optionally narrow to a single org via organizationId filter.
  async findMyOrgInvitations(
    query: QueryAllInvitationsDto,
    requestedBy: User,
  ): Promise<Paginated<Invitation>> {
    const {
      page = 1,
      limit = 20,
      search,
      organizationId,
      status,
      role,
      dateFrom,
      dateTo,
      sortBy = InvitationSortBy.CREATED_AT,
      sortOrder = SortOrder.DESC,
    } = query;

    const managedOrgIds = (requestedBy.organizationUsers ?? [])
      .filter(
        (ou) =>
          ou.status === OrgUserStatus.ACTIVE &&
          (ou.role === OrgUserRole.OWNER || ou.role === OrgUserRole.MANAGER),
      )
      .map((ou) => ou.organizationId);

    if (managedOrgIds.length === 0) {
      return { data: [], meta: buildMeta(0, page, limit) };
    }

    if (organizationId && !managedOrgIds.includes(organizationId)) {
      throw new ForbiddenException('You do not manage this organization');
    }

    const qb = this.invitationRepo
      .createQueryBuilder('inv')
      .leftJoinAndSelect('inv.organization', 'org')
      .leftJoinAndSelect('inv.createdBy', 'createdBy')
      .where(
        organizationId
          ? 'inv.organizationId = :organizationId'
          : 'inv.organizationId IN (:...managedOrgIds)',
        organizationId ? { organizationId } : { managedOrgIds },
      );

    if (search) {
      qb.andWhere('inv.email ILIKE :search', { search: `%${search}%` });
    }
    if (status) {
      qb.andWhere('inv.status = :status', { status });
    }
    if (role) {
      qb.andWhere('inv.role = :role', { role });
    }
    if (dateFrom) {
      qb.andWhere('inv.createdAt >= :dateFrom', {
        dateFrom: new Date(dateFrom),
      });
    }
    if (dateTo) {
      qb.andWhere('inv.createdAt <= :dateTo', {
        dateTo: new Date(new Date(dateTo).setHours(23, 59, 59, 999)),
      });
    }

    const sortColumn: Record<InvitationSortBy, string> = {
      [InvitationSortBy.EMAIL]: 'inv.email',
      [InvitationSortBy.ROLE]: 'inv.role',
      [InvitationSortBy.STATUS]: 'inv.status',
      [InvitationSortBy.CREATED_AT]: 'inv.createdAt',
      [InvitationSortBy.EXPIRES_AT]: 'inv.expiresAt',
    };
    qb.orderBy(sortColumn[sortBy] ?? 'inv.createdAt', sortOrder);

    const [data, total] = await qb
      .skip((page - 1) * limit)
      .take(limit)
      .getManyAndCount();

    return { data, meta: buildMeta(total, page, limit) };
  }

  // ── Resend invitation ──────────────────────────────────────────────────────
  async resend(
    invitationId: number,
    requestedBy: User,
  ): Promise<{ message: string }> {
    const invitation = await this.invitationRepo.findOne({
      where: { id: invitationId },
      relations: ['organization'],
    });
    if (!invitation) throw new NotFoundException('Invitation not found');

    this.assertCanManage(requestedBy, invitation.organizationId);

    if (invitation.status === InvitationStatus.ACCEPTED) {
      throw new BadRequestException(
        'This invitation has already been accepted',
      );
    }

    const newToken = crypto.randomBytes(32).toString('hex');
    const expiresAt = new Date();
    expiresAt.setDate(expiresAt.getDate() + 7);

    invitation.token = newToken;
    invitation.expiresAt = expiresAt;
    invitation.status = InvitationStatus.PENDING;
    await this.invitationRepo.save(invitation);

    void this.mailService.sendInvitation({
      to: invitation.email,
      orgName: invitation.organization.name,
      inviterName: requestedBy.name,
      role: invitation.role,
      token: newToken,
    });

    return { message: `Invitation resent to ${invitation.email}` };
  }

  // ── Revoke invitation ──────────────────────────────────────────────────────
  async revoke(
    invitationId: number,
    requestedBy: User,
  ): Promise<{ message: string }> {
    const invitation = await this.invitationRepo.findOne({
      where: { id: invitationId },
    });
    if (!invitation) throw new NotFoundException('Invitation not found');

    this.assertCanManage(requestedBy, invitation.organizationId);

    if (invitation.status === InvitationStatus.ACCEPTED) {
      throw new BadRequestException(
        'Cannot revoke an invitation that has already been accepted',
      );
    }
    if (invitation.status === InvitationStatus.EXPIRED) {
      throw new BadRequestException('This invitation is already expired');
    }

    invitation.status = InvitationStatus.EXPIRED;
    await this.invitationRepo.save(invitation);

    return { message: `Invitation for ${invitation.email} has been revoked` };
  }

  // ── Helpers ────────────────────────────────────────────────────────────────
  private assertCanManage(user: User, orgId: number): void {
    if (user.systemRole === SystemRole.SUPER_ADMIN) return;

    const membership = (user.organizationUsers ?? []).find(
      (ou) =>
        ou.organizationId === orgId &&
        ou.status === OrgUserStatus.ACTIVE &&
        (ou.role === OrgUserRole.OWNER || ou.role === OrgUserRole.MANAGER),
    );

    if (!membership) {
      throw new ForbiddenException(
        'You must be an owner or manager of this organization to manage its invitations',
      );
    }
  }
}

const ROLE_DESCRIPTIONS: Record<OrgUserRole, string> = {
  [OrgUserRole.OWNER]:
    'As an Owner you have full control over the organization, properties, and team.',
  [OrgUserRole.MANAGER]:
    "As a Manager you'll handle tenants, leases, payments and maintenance for this organization.",
  [OrgUserRole.TENANT]:
    'As a Tenant you can view your lease, invoices, and submit maintenance requests.',
  [OrgUserRole.MAINTENANCE]:
    'As Maintenance Staff you can view and update maintenance tasks assigned to you.',
};

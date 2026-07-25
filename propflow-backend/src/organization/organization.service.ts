import {
  BadRequestException,
  ConflictException,
  Injectable,
  NotFoundException,
} from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import * as bcrypt from 'bcrypt';
import * as crypto from 'crypto';
import { Organization } from './entities/organization.entity';
import { OrganizationUser } from './entities/organization-user.entity';
import { Invitation } from '../auth/entities/invitation.entity';
import { User } from '../users/entities/user.entity';
import {
  InvitationStatus,
  OrgStatus,
  OrgUserRole,
  OrgUserStatus,
} from '../common/enums';
import { CreateOrganizationDto } from './dto/create-organization.dto';
import { InviteUserDto } from './dto/invite-user.dto';
import { MailService } from '../mail/mail.service';
import { QueryOrganizationsDto, OrgSortBy } from './dto/query-organizations.dto';
import { QueryMembersDto, MemberSortBy } from './dto/query-members.dto';
import { QueryInvitationsDto, InvitationSortBy } from './dto/query-invitations.dto';
import { buildMeta, Paginated } from '../common/helpers/paginate';
import { SortOrder } from '../common/dto/pagination-query.dto';

@Injectable()
export class OrganizationService {
  constructor(
    @InjectRepository(Organization)
    private readonly orgRepo: Repository<Organization>,
    @InjectRepository(OrganizationUser)
    private readonly orgUserRepo: Repository<OrganizationUser>,
    @InjectRepository(Invitation)
    private readonly invitationRepo: Repository<Invitation>,
    @InjectRepository(User)
    private readonly userRepo: Repository<User>,
    private readonly mailService: MailService,
  ) {}

  // ── Create organization ───────────────────────────────────────────────────
  async create(dto: CreateOrganizationDto, creator: User): Promise<Organization> {
    const existing = await this.orgRepo.findOne({ where: { name: dto.name } });
    if (existing) throw new ConflictException('Organization name already taken');

    const org = this.orgRepo.create({
      name: dto.name,
      type: dto.type,
      createdById: creator.id,
    });
    return this.orgRepo.save(org);
  }

  // ── List all orgs — paginated, filtered, sorted (super admin) ─────────────
  async findAll(query: QueryOrganizationsDto): Promise<Paginated<Organization>> {
    const {
      page = 1,
      limit = 20,
      search,
      status,
      type,
      dateFrom,
      dateTo,
      sortBy = OrgSortBy.CREATED_AT,
      sortOrder = SortOrder.DESC,
    } = query;

    const qb = this.orgRepo.createQueryBuilder('org');

    if (search) {
      qb.andWhere('org.name ILIKE :search', { search: `%${search}%` });
    }
    if (status) {
      qb.andWhere('org.status = :status', { status });
    }
    if (type) {
      qb.andWhere('org.type = :type', { type });
    }
    if (dateFrom) {
      qb.andWhere('org.createdAt >= :dateFrom', { dateFrom: new Date(dateFrom) });
    }
    if (dateTo) {
      qb.andWhere('org.createdAt <= :dateTo', {
        dateTo: new Date(new Date(dateTo).setHours(23, 59, 59, 999)),
      });
    }

    const sortColumn: Record<OrgSortBy, string> = {
      [OrgSortBy.NAME]: 'org.name',
      [OrgSortBy.STATUS]: 'org.status',
      [OrgSortBy.TYPE]: 'org.type',
      [OrgSortBy.CREATED_AT]: 'org.createdAt',
    };
    qb.orderBy(sortColumn[sortBy] ?? 'org.createdAt', sortOrder);

    const [data, total] = await qb
      .skip((page - 1) * limit)
      .take(limit)
      .getManyAndCount();

    return { data, meta: buildMeta(total, page, limit) };
  }

  // ── Get single org ─────────────────────────────────────────────────────────
  async findOne(orgId: number): Promise<Organization> {
    const org = await this.orgRepo.findOne({
      where: { id: orgId },
      relations: ['organizationUsers', 'organizationUsers.user'],
    });
    if (!org) throw new NotFoundException('Organization not found');
    return org;
  }

  // ── Suspend / activate org ─────────────────────────────────────────────────
  async setStatus(orgId: number, status: OrgStatus): Promise<Organization> {
    const org = await this.findOne(orgId);
    org.status = status;
    return this.orgRepo.save(org);
  }

  // ── Invite user ────────────────────────────────────────────────────────────
  async inviteUser(
    orgId: number,
    dto: InviteUserDto,
    invitedBy: User,
  ): Promise<{ token: string }> {
    const org = await this.findOne(orgId);
    if (org.status !== OrgStatus.ACTIVE) {
      throw new BadRequestException('Organization is not active');
    }

    const existingUser = await this.userRepo.findOne({
      where: { email: dto.email },
    });
    if (existingUser) {
      const membership = await this.orgUserRepo.findOne({
        where: { userId: existingUser.id, organizationId: orgId },
      });
      if (membership && membership.status === OrgUserStatus.ACTIVE) {
        throw new ConflictException(
          'User is already a member of this organization',
        );
      }
    }

    await this.invitationRepo.update(
      {
        email: dto.email,
        organizationId: orgId,
        status: InvitationStatus.PENDING,
      },
      { status: InvitationStatus.EXPIRED },
    );

    const rawToken = crypto.randomBytes(32).toString('hex');
    const expiresAt = new Date();
    expiresAt.setDate(expiresAt.getDate() + 7);

    const invitation = this.invitationRepo.create({
      email: dto.email,
      organizationId: orgId,
      role: dto.role,
      token: rawToken,
      expiresAt,
      createdById: invitedBy.id,
    });
    await this.invitationRepo.save(invitation);

    void this.mailService.sendInvitation({
      to: dto.email,
      orgName: org.name,
      inviterName: invitedBy.name,
      role: dto.role,
      token: rawToken,
    });

    return { token: rawToken };
  }

  // ── Accept invitation ──────────────────────────────────────────────────────
  async acceptInvitation(
    token: string,
    name: string | undefined,
    password: string | undefined,
    phone?: string,
  ): Promise<OrganizationUser> {
    const invitation = await this.invitationRepo.findOne({
      where: { token, status: InvitationStatus.PENDING },
    });

    if (!invitation) {
      throw new NotFoundException('Invitation not found or already used');
    }
    if (invitation.expiresAt < new Date()) {
      invitation.status = InvitationStatus.EXPIRED;
      await this.invitationRepo.save(invitation);
      throw new BadRequestException('Invitation has expired');
    }

    let user = await this.userRepo.findOne({
      where: { email: invitation.email },
    });

    if (!user) {
      if (!name || !password) {
        throw new BadRequestException(
          'name and password are required to create your account',
        );
      }
      const passwordHash = await bcrypt.hash(password, 12);
      user = this.userRepo.create({
        name,
        email: invitation.email,
        passwordHash,
        phone,
        isActive: true,
        emailVerified: true,
      });
      await this.userRepo.save(user);

      void this.mailService.sendWelcome({
        to: user.email,
        name: user.name,
        orgName: (await this.orgRepo.findOneBy({ id: invitation.organizationId }))?.name ?? '',
      });
    }

    const existingMembership = await this.orgUserRepo.findOne({
      where: { userId: user.id, organizationId: invitation.organizationId },
    });
    if (existingMembership) {
      existingMembership.role = invitation.role;
      existingMembership.status = OrgUserStatus.ACTIVE;
      invitation.status = InvitationStatus.ACCEPTED;
      await this.invitationRepo.save(invitation);
      return this.orgUserRepo.save(existingMembership);
    }

    const membership = this.orgUserRepo.create({
      userId: user.id,
      organizationId: invitation.organizationId,
      role: invitation.role,
      status: OrgUserStatus.ACTIVE,
    });

    invitation.status = InvitationStatus.ACCEPTED;
    await this.invitationRepo.save(invitation);
    return this.orgUserRepo.save(membership);
  }

  // ── List members — paginated, filtered, sorted ─────────────────────────────
  async listMembers(
    orgId: number,
    query: QueryMembersDto,
  ): Promise<Paginated<OrganizationUser>> {
    await this.findOne(orgId); // ensure org exists

    const {
      page = 1,
      limit = 20,
      search,
      role,
      status,
      dateFrom,
      dateTo,
      sortBy = MemberSortBy.JOINED_AT,
      sortOrder = SortOrder.DESC,
    } = query;

    const qb = this.orgUserRepo
      .createQueryBuilder('ou')
      .leftJoinAndSelect('ou.user', 'user')
      .where('ou.organizationId = :orgId', { orgId });

    if (search) {
      qb.andWhere(
        '(user.name ILIKE :search OR user.email ILIKE :search)',
        { search: `%${search}%` },
      );
    }
    if (role) {
      qb.andWhere('ou.role = :role', { role });
    }
    if (status) {
      qb.andWhere('ou.status = :status', { status });
    }
    if (dateFrom) {
      qb.andWhere('ou.joinedAt >= :dateFrom', { dateFrom: new Date(dateFrom) });
    }
    if (dateTo) {
      qb.andWhere('ou.joinedAt <= :dateTo', {
        dateTo: new Date(new Date(dateTo).setHours(23, 59, 59, 999)),
      });
    }

    const sortColumn: Record<MemberSortBy, string> = {
      [MemberSortBy.NAME]: 'user.name',
      [MemberSortBy.EMAIL]: 'user.email',
      [MemberSortBy.ROLE]: 'ou.role',
      [MemberSortBy.STATUS]: 'ou.status',
      [MemberSortBy.JOINED_AT]: 'ou.joinedAt',
    };
    qb.orderBy(sortColumn[sortBy] ?? 'ou.joinedAt', sortOrder);

    const [data, total] = await qb
      .skip((page - 1) * limit)
      .take(limit)
      .getManyAndCount();

    return { data, meta: buildMeta(total, page, limit) };
  }

  // ── Remove member ──────────────────────────────────────────────────────────
  async removeMember(orgId: number, userId: number): Promise<void> {
    const membership = await this.orgUserRepo.findOne({
      where: { organizationId: orgId, userId },
    });
    if (!membership) throw new NotFoundException('Member not found');
    if (membership.role === OrgUserRole.OWNER) {
      throw new BadRequestException(
        'Cannot remove the owner of an organization',
      );
    }
    await this.orgUserRepo.remove(membership);
  }

  // ── List invitations — paginated, filtered, sorted ────────────────────────
  async listInvitations(
    orgId: number,
    query: QueryInvitationsDto,
  ): Promise<Paginated<Invitation>> {
    await this.findOne(orgId);

    const {
      page = 1,
      limit = 20,
      search,
      status,
      role,
      dateFrom,
      dateTo,
      sortBy = InvitationSortBy.CREATED_AT,
      sortOrder = SortOrder.DESC,
    } = query;

    const qb = this.invitationRepo
      .createQueryBuilder('inv')
      .leftJoinAndSelect('inv.createdBy', 'createdBy')
      .where('inv.organizationId = :orgId', { orgId });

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
      qb.andWhere('inv.createdAt >= :dateFrom', { dateFrom: new Date(dateFrom) });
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
  async resendInvitation(
    orgId: number,
    invitationId: number,
    requestedBy: User,
  ): Promise<{ message: string }> {
    const org = await this.findOne(orgId);

    const invitation = await this.invitationRepo.findOne({
      where: { id: invitationId, organizationId: orgId },
    });
    if (!invitation) throw new NotFoundException('Invitation not found');

    if (invitation.status === InvitationStatus.ACCEPTED) {
      throw new BadRequestException('This invitation has already been accepted');
    }

    // Generate a fresh token and extend expiry by 7 days
    const newToken = crypto.randomBytes(32).toString('hex');
    const expiresAt = new Date();
    expiresAt.setDate(expiresAt.getDate() + 7);

    invitation.token = newToken;
    invitation.expiresAt = expiresAt;
    invitation.status = InvitationStatus.PENDING;
    await this.invitationRepo.save(invitation);

    void this.mailService.sendInvitation({
      to: invitation.email,
      orgName: org.name,
      inviterName: requestedBy.name,
      role: invitation.role,
      token: newToken,
    });

    return { message: `Invitation resent to ${invitation.email}` };
  }
}

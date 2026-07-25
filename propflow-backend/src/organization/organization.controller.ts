import {
  Body,
  Controller,
  Delete,
  Get,
  Param,
  ParseIntPipe,
  Patch,
  Post,
  Query,
  UseGuards,
} from '@nestjs/common';
import { ApiBearerAuth, ApiOperation, ApiTags } from '@nestjs/swagger';
import { OrganizationService } from './organization.service';
import { CreateOrganizationDto } from './dto/create-organization.dto';
import { InviteUserDto } from './dto/invite-user.dto';
import { AcceptInvitationDto } from './dto/accept-invitation.dto';
import { QueryOrganizationsDto } from './dto/query-organizations.dto';
import { QueryMembersDto } from './dto/query-members.dto';
import { QueryInvitationsDto } from './dto/query-invitations.dto';
import { Invitation } from '../auth/entities/invitation.entity';
import { Paginated } from '../common/helpers/paginate';
import { JwtAuthGuard } from '../auth/guards/jwt-auth.guard';
import { OrgMemberGuard } from '../common/guards/org-member.guard';
import { PermissionsGuard } from '../common/guards/permissions.guard';
import { SuperAdminGuard } from '../common/guards/super-admin.guard';
import { RequirePermission } from '../common/decorators/require-permission.decorator';
import { CurrentUser } from '../common/decorators/current-user.decorator';
import { User } from '../users/entities/user.entity';
import { OrgStatus } from '../common/enums';
import { Permission } from '../common/constants/permissions';

@ApiTags('organizations')
@Controller('organizations')
export class OrganizationController {
  constructor(private readonly organizationService: OrganizationService) {}

  // ── Super admin: create org ───────────────────────────────────────────────
  @Post()
  @ApiBearerAuth()
  @UseGuards(JwtAuthGuard, SuperAdminGuard)
  @ApiOperation({ summary: 'Create a new organization (super admin only)' })
  create(@Body() dto: CreateOrganizationDto, @CurrentUser() user: User) {
    return this.organizationService.create(dto, user);
  }

  // ── Super admin: list all orgs ────────────────────────────────────────────
  @Get()
  @ApiBearerAuth()
  @UseGuards(JwtAuthGuard, SuperAdminGuard)
  @ApiOperation({
    summary:
      'List all organizations (super admin) — filterable by status, type, date range; searchable by name; sortable',
  })
  findAll(@Query() query: QueryOrganizationsDto) {
    return this.organizationService.findAll(query);
  }

  // ── Public: accept invitation ─────────────────────────────────────────────
  @Post('invitations/accept')
  @ApiOperation({
    summary:
      'Accept an organization invitation. Existing users supply only the token; new users must also provide name and password.',
  })
  acceptInvitation(@Body() dto: AcceptInvitationDto) {
    return this.organizationService.acceptInvitation(
      dto.token,
      dto.name,
      dto.password,
      dto.phone,
    );
  }

  // ── Super admin: get single org ───────────────────────────────────────────
  @Get(':orgId')
  @ApiBearerAuth()
  @UseGuards(JwtAuthGuard, SuperAdminGuard)
  @ApiOperation({ summary: 'Get organization details (super admin only)' })
  findOne(@Param('orgId', ParseIntPipe) orgId: number) {
    return this.organizationService.findOne(orgId);
  }

  // ── Super admin: suspend org ──────────────────────────────────────────────
  @Patch(':orgId/suspend')
  @ApiBearerAuth()
  @UseGuards(JwtAuthGuard, SuperAdminGuard)
  @ApiOperation({ summary: 'Suspend an organization (super admin only)' })
  suspend(@Param('orgId', ParseIntPipe) orgId: number) {
    return this.organizationService.setStatus(orgId, OrgStatus.SUSPENDED);
  }

  // ── Super admin: activate org ─────────────────────────────────────────────
  @Patch(':orgId/activate')
  @ApiBearerAuth()
  @UseGuards(JwtAuthGuard, SuperAdminGuard)
  @ApiOperation({
    summary: 'Activate a suspended organization (super admin only)',
  })
  activate(@Param('orgId', ParseIntPipe) orgId: number) {
    return this.organizationService.setStatus(orgId, OrgStatus.ACTIVE);
  }

  // ── Org member: invite user ───────────────────────────────────────────────
  @Post(':orgId/invite')
  @ApiBearerAuth()
  @UseGuards(JwtAuthGuard, OrgMemberGuard, PermissionsGuard)
  @RequirePermission(Permission.MANAGE_TENANTS)
  @ApiOperation({
    summary: 'Invite a user to join the organization (owner / manager)',
  })
  inviteUser(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Body() dto: InviteUserDto,
    @CurrentUser() user: User,
  ) {
    return this.organizationService.inviteUser(orgId, dto, user);
  }

  // ── Org member: list members — paginated, filtered, sorted ────────────────
  @Get(':orgId/members')
  @ApiBearerAuth()
  @UseGuards(JwtAuthGuard, OrgMemberGuard, PermissionsGuard)
  @RequirePermission(Permission.MANAGE_TENANTS, Permission.VIEW_OWN_DATA)
  @ApiOperation({
    summary:
      'List members of an organization — filterable by role, status, date range; searchable by name / email; sortable',
  })
  listMembers(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Query() query: QueryMembersDto,
  ) {
    return this.organizationService.listMembers(orgId, query);
  }

  // ── Org member: remove member ─────────────────────────────────────────────
  @Delete(':orgId/members/:userId')
  @ApiBearerAuth()
  @UseGuards(JwtAuthGuard, OrgMemberGuard, PermissionsGuard)
  @RequirePermission(Permission.MANAGE_TENANTS)
  @ApiOperation({ summary: 'Remove a member from an organization' })
  removeMember(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('userId', ParseIntPipe) userId: number,
  ) {
    return this.organizationService.removeMember(orgId, userId);
  }

  // ── List invitations — paginated, filtered, sorted ────────────────────────
  @Get(':orgId/invitations')
  @ApiBearerAuth()
  @UseGuards(JwtAuthGuard, OrgMemberGuard, PermissionsGuard)
  @RequirePermission(Permission.MANAGE_TENANTS)
  @ApiOperation({
    summary:
      'List invitations for an organization — filterable by status, role, date range; searchable by email; sortable',
  })
  listInvitations(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Query() query: QueryInvitationsDto,
  ): Promise<Paginated<Invitation>> {
    return this.organizationService.listInvitations(orgId, query);
  }

  // ── Resend a pending invitation ────────────────────────────────────────────
  @Post(':orgId/invitations/:invitationId/resend')
  @ApiBearerAuth()
  @UseGuards(JwtAuthGuard, OrgMemberGuard, PermissionsGuard)
  @RequirePermission(Permission.MANAGE_TENANTS)
  @ApiOperation({
    summary:
      'Resend a pending invitation — generates a new token and extends expiry by 7 days',
  })
  resendInvitation(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('invitationId', ParseIntPipe) invitationId: number,
    @CurrentUser() user: User,
  ): Promise<{ message: string }> {
    return this.organizationService.resendInvitation(orgId, invitationId, user);
  }
}

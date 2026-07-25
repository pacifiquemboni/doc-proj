import {
  Controller,
  Get,
  Param,
  ParseIntPipe,
  Query,
  UseGuards,
} from '@nestjs/common';
import { ApiBearerAuth, ApiOperation, ApiTags } from '@nestjs/swagger';
import { UsersService } from './users.service';
import { QueryUsersDto } from './dto/query-users.dto';
import { JwtAuthGuard } from '../auth/guards/jwt-auth.guard';
import { OrgMemberGuard } from '../common/guards/org-member.guard';
import { PermissionsGuard } from '../common/guards/permissions.guard';
import { SuperAdminGuard } from '../common/guards/super-admin.guard';
import { RequirePermission } from '../common/decorators/require-permission.decorator';
import { CurrentUser } from '../common/decorators/current-user.decorator';
import { User } from './entities/user.entity';
import { Permission } from '../common/constants/permissions';

@ApiTags('users')
@Controller('users')
export class UsersController {
  constructor(private readonly usersService: UsersService) {}

  // ── Current user profile ──────────────────────────────────────────────────
  @Get('me')
  @ApiBearerAuth()
  @UseGuards(JwtAuthGuard)
  @ApiOperation({ summary: 'Get the current user profile' })
  getProfile(@CurrentUser() user: User) {
    // eslint-disable-next-line @typescript-eslint/no-unused-vars
    const { passwordHash, ...safe } = user;
    return safe;
  }

  // ── Current user: list their orgs ─────────────────────────────────────────
  @Get('me/organizations')
  @ApiBearerAuth()
  @UseGuards(JwtAuthGuard)
  @ApiOperation({
    summary:
      'List all organizations the current user belongs to with their role — primary post-login call',
  })
  getMyOrganizations(@CurrentUser() user: User) {
    return this.usersService.getOrganizations(user.id);
  }

  // ── Super admin: all users across the system ──────────────────────────────
  @Get()
  @ApiBearerAuth()
  @UseGuards(JwtAuthGuard, SuperAdminGuard)
  @ApiOperation({
    summary:
      'List all users (super admin) — searchable by name/email; filterable by systemRole, orgRole, organizationId, isActive, date range; sortable',
  })
  findAll(@Query() query: QueryUsersDto) {
    return this.usersService.findAll(query);
  }

  // ── Org admin: users scoped to their org ─────────────────────────────────
  @Get('in-org/:orgId')
  @ApiBearerAuth()
  @UseGuards(JwtAuthGuard, OrgMemberGuard, PermissionsGuard)
  @RequirePermission(Permission.MANAGE_TENANTS)
  @ApiOperation({
    summary:
      'List users in a specific organization (owner / manager) — searchable by name/email; filterable by orgRole, isActive, date range; sortable',
  })
  findByOrg(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Query() query: QueryUsersDto,
  ) {
    return this.usersService.findByOrg(orgId, query);
  }
}

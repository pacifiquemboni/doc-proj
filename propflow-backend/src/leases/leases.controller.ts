import {
  Body,
  Controller,
  Get,
  Param,
  ParseIntPipe,
  Patch,
  Post,
  Query,
  UseGuards,
} from '@nestjs/common';
import { ApiBearerAuth, ApiOperation, ApiTags } from '@nestjs/swagger';
import { LeasesService } from './leases.service';
import { CreateLeaseDto } from './dto/create-lease.dto';
import { UpdateLeaseDto } from './dto/update-lease.dto';
import { QueryLeasesDto } from './dto/query-leases.dto';
import { RenewLeaseDto } from './dto/renew-lease.dto';
import { JwtAuthGuard } from '../auth/guards/jwt-auth.guard';
import { OrgMemberGuard } from '../common/guards/org-member.guard';
import { PermissionsGuard } from '../common/guards/permissions.guard';
import { RequirePermission } from '../common/decorators/require-permission.decorator';
import { CurrentUser } from '../common/decorators/current-user.decorator';
import { User } from '../users/entities/user.entity';
import { Permission } from '../common/constants/permissions';

@ApiTags('leases')
@ApiBearerAuth()
@UseGuards(JwtAuthGuard, OrgMemberGuard, PermissionsGuard)
@Controller('organizations/:orgId/leases')
export class LeasesController {
  constructor(private readonly leasesService: LeasesService) {}

  @Post()
  @RequirePermission(Permission.MANAGE_LEASES)
  @ApiOperation({ summary: 'Create a lease — assigns a tenant to a unit' })
  create(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Body() dto: CreateLeaseDto,
    @CurrentUser() user: User,
  ) {
    return this.leasesService.create(orgId, dto, user);
  }

  @Get()
  @RequirePermission(Permission.MANAGE_LEASES, Permission.VIEW_OWN_DATA)
  @ApiOperation({
    summary:
      'List leases — filterable by status, tenantId, unitId, propertyId, date ranges; searchable by tenant name/email',
  })
  findAll(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Query() query: QueryLeasesDto,
    @CurrentUser() user: User,
  ) {
    return this.leasesService.findAll(orgId, query, user);
  }

  @Get(':leaseId')
  @RequirePermission(Permission.MANAGE_LEASES, Permission.VIEW_OWN_DATA)
  @ApiOperation({ summary: 'Get a single lease with tenant and unit details' })
  findOne(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('leaseId', ParseIntPipe) leaseId: number,
  ) {
    return this.leasesService.findOne(orgId, leaseId);
  }

  @Patch(':leaseId')
  @RequirePermission(Permission.MANAGE_LEASES)
  @ApiOperation({ summary: 'Update a lease' })
  update(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('leaseId', ParseIntPipe) leaseId: number,
    @Body() dto: UpdateLeaseDto,
  ) {
    return this.leasesService.update(orgId, leaseId, dto);
  }

  @Patch(':leaseId/terminate')
  @RequirePermission(Permission.MANAGE_LEASES)
  @ApiOperation({ summary: 'Terminate a lease — marks unit as vacant' })
  terminate(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('leaseId', ParseIntPipe) leaseId: number,
  ) {
    return this.leasesService.terminate(orgId, leaseId);
  }

  @Patch(':leaseId/renew')
  @RequirePermission(Permission.MANAGE_LEASES)
  @ApiOperation({
    summary: 'Renew a lease with a new end date and optional rent update',
  })
  renew(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('leaseId', ParseIntPipe) leaseId: number,
    @Body() dto: RenewLeaseDto,
  ) {
    return this.leasesService.renew(orgId, leaseId, dto);
  }
}

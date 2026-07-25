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
import { MaintenanceService } from './maintenance.service';
import { CreateMaintenanceDto } from './dto/create-maintenance.dto';
import { UpdateMaintenanceDto } from './dto/update-maintenance.dto';
import { QueryMaintenanceDto } from './dto/query-maintenance.dto';
import { AssignMaintenanceDto } from './dto/assign-maintenance.dto';
import { UpdateStatusDto } from './dto/update-status.dto';
import { JwtAuthGuard } from '../auth/guards/jwt-auth.guard';
import { OrgMemberGuard } from '../common/guards/org-member.guard';
import { PermissionsGuard } from '../common/guards/permissions.guard';
import { RequirePermission } from '../common/decorators/require-permission.decorator';
import { CurrentUser } from '../common/decorators/current-user.decorator';
import { User } from '../users/entities/user.entity';
import { Permission } from '../common/constants/permissions';

@ApiTags('maintenance')
@ApiBearerAuth()
@UseGuards(JwtAuthGuard, OrgMemberGuard, PermissionsGuard)
@Controller('organizations/:orgId/maintenance')
export class MaintenanceController {
  constructor(private readonly maintenanceService: MaintenanceService) {}

  @Post()
  @RequirePermission(Permission.MANAGE_MAINTENANCE, Permission.VIEW_OWN_DATA)
  @ApiOperation({ summary: 'Submit a maintenance request' })
  create(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Body() dto: CreateMaintenanceDto,
    @CurrentUser() user: User,
  ) {
    return this.maintenanceService.create(orgId, dto, user);
  }

  @Get()
  @RequirePermission(Permission.MANAGE_MAINTENANCE, Permission.VIEW_OWN_DATA)
  @ApiOperation({
    summary:
      'List maintenance requests — filterable by status, priority, unitId, propertyId, assignedToId, dateRange; searchable by title',
  })
  findAll(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Query() query: QueryMaintenanceDto,
    @CurrentUser() user: User,
  ) {
    return this.maintenanceService.findAll(orgId, query, user);
  }

  @Get(':requestId')
  @RequirePermission(Permission.MANAGE_MAINTENANCE, Permission.VIEW_OWN_DATA)
  @ApiOperation({ summary: 'Get a single maintenance request' })
  findOne(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('requestId', ParseIntPipe) requestId: number,
  ) {
    return this.maintenanceService.findOne(orgId, requestId);
  }

  @Patch(':requestId')
  @RequirePermission(Permission.MANAGE_MAINTENANCE)
  @ApiOperation({ summary: 'Update a maintenance request (owner/manager)' })
  update(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('requestId', ParseIntPipe) requestId: number,
    @Body() dto: UpdateMaintenanceDto,
  ) {
    return this.maintenanceService.update(orgId, requestId, dto);
  }

  @Patch(':requestId/assign')
  @RequirePermission(Permission.ASSIGN_TASKS)
  @ApiOperation({ summary: 'Assign a maintenance request to a staff member' })
  assign(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('requestId', ParseIntPipe) requestId: number,
    @Body() dto: AssignMaintenanceDto,
  ) {
    return this.maintenanceService.assign(orgId, requestId, dto);
  }

  @Patch(':requestId/status')
  @RequirePermission(Permission.MANAGE_MAINTENANCE)
  @ApiOperation({
    summary:
      'Update request status (maintenance staff can update their assigned tasks)',
  })
  updateStatus(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('requestId', ParseIntPipe) requestId: number,
    @Body() dto: UpdateStatusDto,
  ) {
    return this.maintenanceService.updateStatus(orgId, requestId, dto);
  }
}

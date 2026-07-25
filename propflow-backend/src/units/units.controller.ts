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
import { UnitsService } from './units.service';
import { CreateUnitDto } from './dto/create-unit.dto';
import { UpdateUnitDto } from './dto/update-unit.dto';
import { QueryUnitsDto } from './dto/query-units.dto';
import { JwtAuthGuard } from '../auth/guards/jwt-auth.guard';
import { OrgMemberGuard } from '../common/guards/org-member.guard';
import { PermissionsGuard } from '../common/guards/permissions.guard';
import { RequirePermission } from '../common/decorators/require-permission.decorator';
import { CurrentUser } from '../common/decorators/current-user.decorator';
import { User } from '../users/entities/user.entity';
import { Permission } from '../common/constants/permissions';

@ApiTags('units')
@ApiBearerAuth()
@UseGuards(JwtAuthGuard, OrgMemberGuard, PermissionsGuard)
@Controller('organizations/:orgId/properties/:propertyId/units')
export class UnitsController {
  constructor(private readonly unitsService: UnitsService) {}

  @Post()
  @RequirePermission(Permission.MANAGE_UNITS)
  @ApiOperation({ summary: 'Add a unit to a property' })
  create(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('propertyId', ParseIntPipe) propertyId: number,
    @Body() dto: CreateUnitDto,
  ) {
    return this.unitsService.create(orgId, propertyId, dto);
  }

  @Get()
  @ApiOperation({
    summary:
      'List units in a property — filterable by status, type, rent range; searchable by unit number',
  })
  findAll(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('propertyId', ParseIntPipe) propertyId: number,
    @Query() query: QueryUnitsDto,
  ) {
    return this.unitsService.findAll(orgId, query, propertyId);
  }

  @Get('generate-number')
  @RequirePermission(Permission.MANAGE_UNITS)
  @ApiOperation({
    summary:
      'Generate the next available unit number for this property. ' +
      'Format: {ORG_INITIALS}-{PROP_INITIALS}-{NNN} (e.g. AP-DN-001). ' +
      'Counter is scoped per property; uses MAX so deleted units never cause duplicates.',
  })
  generateNumber(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('propertyId', ParseIntPipe) propertyId: number,
  ) {
    return this.unitsService.generateUnitNumber(orgId, propertyId);
  }

  @Get(':unitId')
  @ApiOperation({ summary: 'Get a single unit' })
  findOne(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('propertyId', ParseIntPipe) propertyId: number,
    @Param('unitId', ParseIntPipe) unitId: number,
  ) {
    return this.unitsService.findOneByProperty(orgId, propertyId, unitId);
  }

  @Patch(':unitId')
  @RequirePermission(Permission.MANAGE_UNITS)
  @ApiOperation({ summary: 'Update a unit' })
  update(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('propertyId', ParseIntPipe) propertyId: number,
    @Param('unitId', ParseIntPipe) unitId: number,
    @Body() dto: UpdateUnitDto,
  ) {
    return this.unitsService.update(orgId, propertyId, unitId, dto);
  }

  @Delete(':unitId')
  @RequirePermission(Permission.MANAGE_UNITS)
  @ApiOperation({ summary: 'Delete a unit (owner only)' })
  remove(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('propertyId', ParseIntPipe) propertyId: number,
    @Param('unitId', ParseIntPipe) unitId: number,
  ) {
    return this.unitsService.remove(orgId, propertyId, unitId);
  }
}

// ── Cross-property unit listing ───────────────────────────────────────────────

@ApiTags('units')
@ApiBearerAuth()
@UseGuards(JwtAuthGuard, OrgMemberGuard, PermissionsGuard)
@Controller('organizations/:orgId/units')
export class OrgUnitsController {
  constructor(private readonly unitsService: UnitsService) {}

  @Get('my-units')
  @RequirePermission(Permission.VIEW_OWN_DATA)
  @ApiOperation({
    summary:
      "List the authenticated tenant's units — returns units where the caller has an active or pending lease, including lease details and property info.",
  })
  findMyUnits(
    @Param('orgId', ParseIntPipe) orgId: number,
    @CurrentUser() user: User,
  ) {
    return this.unitsService.findMyUnits(orgId, user.id);
  }

  @Get()
  @RequirePermission(Permission.MANAGE_UNITS)
  @ApiOperation({
    summary:
      'List all units across the org — filterable by propertyId, status, type, rent range',
  })
  findAll(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Query() query: QueryUnitsDto,
  ) {
    return this.unitsService.findAll(orgId, query);
  }
}

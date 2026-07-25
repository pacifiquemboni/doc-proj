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
import { PropertiesService } from './properties.service';
import { CreatePropertyDto } from './dto/create-property.dto';
import { UpdatePropertyDto } from './dto/update-property.dto';
import { QueryPropertiesDto } from './dto/query-properties.dto';
import { JwtAuthGuard } from '../auth/guards/jwt-auth.guard';
import { OrgMemberGuard } from '../common/guards/org-member.guard';
import { PermissionsGuard } from '../common/guards/permissions.guard';
import { RequirePermission } from '../common/decorators/require-permission.decorator';
import { CurrentUser } from '../common/decorators/current-user.decorator';
import { User } from '../users/entities/user.entity';
import { Permission } from '../common/constants/permissions';
import { PropertyStatus } from '../common/enums';

@ApiTags('properties')
@ApiBearerAuth()
@UseGuards(JwtAuthGuard, OrgMemberGuard, PermissionsGuard)
@Controller('organizations/:orgId/properties')
export class PropertiesController {
  constructor(private readonly propertiesService: PropertiesService) {}

  @Post()
  @RequirePermission(Permission.MANAGE_PROPERTIES)
  @ApiOperation({ summary: 'Create a new property' })
  create(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Body() dto: CreatePropertyDto,
    @CurrentUser() user: User,
  ) {
    return this.propertiesService.create(orgId, dto, user);
  }

  @Get()
  @RequirePermission(Permission.MANAGE_PROPERTIES)
  @ApiOperation({
    summary:
      'List properties — filterable by status, type; searchable by name, address, city. Tenants are not permitted.',
  })
  findAll(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Query() query: QueryPropertiesDto,
    @CurrentUser() user: User,
  ) {
    return this.propertiesService.findAll(orgId, query, user);
  }

  @Get(':propertyId')
  @RequirePermission(Permission.MANAGE_PROPERTIES)
  @ApiOperation({
    summary: 'Get a single property. Tenants are not permitted.',
  })
  findOne(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('propertyId', ParseIntPipe) propertyId: number,
  ) {
    return this.propertiesService.findOne(orgId, propertyId);
  }

  @Patch(':propertyId')
  @RequirePermission(Permission.MANAGE_PROPERTIES)
  @ApiOperation({ summary: 'Update a property' })
  update(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('propertyId', ParseIntPipe) propertyId: number,
    @Body() dto: UpdatePropertyDto,
  ) {
    return this.propertiesService.update(orgId, propertyId, dto);
  }

  @Patch(':propertyId/deactivate')
  @RequirePermission(Permission.MANAGE_PROPERTIES)
  @ApiOperation({ summary: 'Deactivate a property' })
  deactivate(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('propertyId', ParseIntPipe) propertyId: number,
  ) {
    return this.propertiesService.setStatus(
      orgId,
      propertyId,
      PropertyStatus.INACTIVE,
    );
  }

  @Patch(':propertyId/activate')
  @RequirePermission(Permission.MANAGE_PROPERTIES)
  @ApiOperation({ summary: 'Activate a property' })
  activate(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('propertyId', ParseIntPipe) propertyId: number,
  ) {
    return this.propertiesService.setStatus(
      orgId,
      propertyId,
      PropertyStatus.ACTIVE,
    );
  }

  @Delete(':propertyId')
  @RequirePermission(Permission.MANAGE_PROPERTIES)
  @ApiOperation({ summary: 'Delete a property (owner only)' })
  remove(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('propertyId', ParseIntPipe) propertyId: number,
    @CurrentUser() user: User,
  ) {
    return this.propertiesService.remove(orgId, propertyId, user);
  }
}

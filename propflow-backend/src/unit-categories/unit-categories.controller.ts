import {
  Body,
  Controller,
  Delete,
  Get,
  HttpCode,
  HttpStatus,
  Param,
  ParseIntPipe,
  Patch,
  Post,
  UseGuards,
} from '@nestjs/common';
import { ApiBearerAuth, ApiOperation, ApiTags } from '@nestjs/swagger';
import { UnitCategoriesService } from './unit-categories.service';
import { CreateUnitCategoryDto } from './dto/create-unit-category.dto';
import { UpdateUnitCategoryDto } from './dto/update-unit-category.dto';
import { JwtAuthGuard } from '../auth/guards/jwt-auth.guard';
import { OrgMemberGuard } from '../common/guards/org-member.guard';
import { PermissionsGuard } from '../common/guards/permissions.guard';
import { RequirePermission } from '../common/decorators/require-permission.decorator';
import { Permission } from '../common/constants/permissions';

@ApiTags('unit-categories')
@ApiBearerAuth()
@UseGuards(JwtAuthGuard, OrgMemberGuard, PermissionsGuard)
@Controller('organizations/:orgId/unit-categories')
export class UnitCategoriesController {
  constructor(private readonly service: UnitCategoriesService) {}

  @Post()
  @RequirePermission(Permission.MANAGE_UNITS)
  @ApiOperation({ summary: 'Create a unit category for this organization' })
  create(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Body() dto: CreateUnitCategoryDto,
  ) {
    return this.service.create(orgId, dto);
  }

  @Get()
  @ApiOperation({ summary: 'List all unit categories for this organization' })
  findAll(@Param('orgId', ParseIntPipe) orgId: number) {
    return this.service.findAll(orgId);
  }

  @Get(':id')
  @ApiOperation({ summary: 'Get a single unit category' })
  findOne(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('id', ParseIntPipe) id: number,
  ) {
    return this.service.findOne(orgId, id);
  }

  @Patch(':id')
  @RequirePermission(Permission.MANAGE_UNITS)
  @ApiOperation({ summary: 'Update a unit category' })
  update(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('id', ParseIntPipe) id: number,
    @Body() dto: UpdateUnitCategoryDto,
  ) {
    return this.service.update(orgId, id, dto);
  }

  @Delete(':id')
  @RequirePermission(Permission.MANAGE_UNITS)
  @HttpCode(HttpStatus.NO_CONTENT)
  @ApiOperation({
    summary:
      'Delete a unit category. Units using this category will have their category set to null.',
  })
  remove(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('id', ParseIntPipe) id: number,
  ) {
    return this.service.remove(orgId, id);
  }
}

import {
  Controller,
  Get,
  Param,
  ParseIntPipe,
  Query,
  UseGuards,
} from '@nestjs/common';
import { ApiBearerAuth, ApiOperation, ApiTags } from '@nestjs/swagger';
import { ReportsService } from './reports.service';
import { QueryReportsDto } from './dto/query-reports.dto';
import { JwtAuthGuard } from '../auth/guards/jwt-auth.guard';
import { OrgMemberGuard } from '../common/guards/org-member.guard';
import { PermissionsGuard } from '../common/guards/permissions.guard';
import { RequirePermission } from '../common/decorators/require-permission.decorator';
import { Permission } from '../common/constants/permissions';

@ApiTags('reports')
@ApiBearerAuth()
@UseGuards(JwtAuthGuard, OrgMemberGuard, PermissionsGuard)
@RequirePermission(Permission.VIEW_REPORTS)
@Controller('organizations/:orgId/reports')
export class ReportsController {
  constructor(private readonly reportsService: ReportsService) {}

  @Get('dashboard')
  @ApiOperation({
    summary:
      'Main dashboard — occupancy rate, outstanding balances, overdue count, this month collection, maintenance summary',
  })
  getDashboard(@Param('orgId', ParseIntPipe) orgId: number) {
    return this.reportsService.getDashboard(orgId);
  }

  @Get('income')
  @ApiOperation({
    summary:
      'Income report — total collected, monthly breakdown; filterable by propertyId, dateFrom, dateTo',
  })
  getIncome(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Query() query: QueryReportsDto,
  ) {
    return this.reportsService.getIncomeReport(orgId, query);
  }

  @Get('outstanding')
  @ApiOperation({
    summary:
      'Outstanding balances per tenant — filterable by propertyId, tenantId',
  })
  getOutstanding(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Query() query: QueryReportsDto,
  ) {
    return this.reportsService.getOutstandingReport(orgId, query);
  }

  @Get('occupancy')
  @ApiOperation({
    summary: 'Occupancy rate per property — filterable by propertyId',
  })
  getOccupancy(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Query() query: QueryReportsDto,
  ) {
    return this.reportsService.getOccupancyReport(orgId, query);
  }
}

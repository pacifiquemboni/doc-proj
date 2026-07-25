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
import { InvoicesService } from './invoices.service';
import { CreateInvoiceDto } from './dto/create-invoice.dto';
import { UpdateInvoiceDto } from './dto/update-invoice.dto';
import { QueryInvoicesDto } from './dto/query-invoices.dto';
import { JwtAuthGuard } from '../auth/guards/jwt-auth.guard';
import { OrgMemberGuard } from '../common/guards/org-member.guard';
import { PermissionsGuard } from '../common/guards/permissions.guard';
import { RequirePermission } from '../common/decorators/require-permission.decorator';
import { CurrentUser } from '../common/decorators/current-user.decorator';
import { User } from '../users/entities/user.entity';
import { Permission } from '../common/constants/permissions';

@ApiTags('invoices')
@ApiBearerAuth()
@UseGuards(JwtAuthGuard, OrgMemberGuard, PermissionsGuard)
@Controller('organizations/:orgId/invoices')
export class InvoicesController {
  constructor(private readonly invoicesService: InvoicesService) {}

  @Post()
  @RequirePermission(Permission.MANAGE_PAYMENTS)
  @ApiOperation({ summary: 'Create a manual invoice for a lease' })
  create(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Body() dto: CreateInvoiceDto,
  ) {
    return this.invoicesService.create(orgId, dto);
  }

  @Post('generate')
  @RequirePermission(Permission.MANAGE_PAYMENTS)
  @ApiOperation({
    summary:
      'Auto-generate invoices for all active leases (current billing period)',
  })
  generate(@Param('orgId', ParseIntPipe) orgId: number) {
    return this.invoicesService.generateForActiveLeases(orgId);
  }

  @Post('mark-overdue')
  @RequirePermission(Permission.MANAGE_PAYMENTS)
  @ApiOperation({
    summary: 'Mark all past-due pending/partial invoices as overdue',
  })
  markOverdue(@Param('orgId', ParseIntPipe) orgId: number) {
    return this.invoicesService.markOverdueBatch(orgId);
  }

  @Get()
  @RequirePermission(Permission.MANAGE_PAYMENTS, Permission.VIEW_OWN_DATA)
  @ApiOperation({
    summary:
      'List invoices — filterable by status, tenantId, leaseId, unitId, propertyId, due date range; searchable by tenant name',
  })
  findAll(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Query() query: QueryInvoicesDto,
    @CurrentUser() user: User,
  ) {
    return this.invoicesService.findAll(orgId, query, user);
  }

  @Get(':invoiceId')
  @RequirePermission(Permission.MANAGE_PAYMENTS, Permission.VIEW_OWN_DATA)
  @ApiOperation({ summary: 'Get a single invoice with payment allocations' })
  findOne(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('invoiceId', ParseIntPipe) invoiceId: number,
  ) {
    return this.invoicesService.findOne(orgId, invoiceId);
  }

  @Patch(':invoiceId')
  @RequirePermission(Permission.MANAGE_PAYMENTS)
  @ApiOperation({ summary: 'Update an invoice' })
  update(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('invoiceId', ParseIntPipe) invoiceId: number,
    @Body() dto: UpdateInvoiceDto,
  ) {
    return this.invoicesService.update(orgId, invoiceId, dto);
  }
}

import {
  Body,
  Controller,
  Delete,
  Get,
  Param,
  ParseIntPipe,
  Post,
  Query,
  UseGuards,
} from '@nestjs/common';
import { ApiBearerAuth, ApiOperation, ApiTags } from '@nestjs/swagger';
import { PaymentsService } from './payments.service';
import { CreatePaymentDto } from './dto/create-payment.dto';
import { QueryPaymentsDto } from './dto/query-payments.dto';
import { JwtAuthGuard } from '../auth/guards/jwt-auth.guard';
import { OrgMemberGuard } from '../common/guards/org-member.guard';
import { PermissionsGuard } from '../common/guards/permissions.guard';
import { RequirePermission } from '../common/decorators/require-permission.decorator';
import { CurrentUser } from '../common/decorators/current-user.decorator';
import { User } from '../users/entities/user.entity';
import { Permission } from '../common/constants/permissions';

@ApiTags('payments')
@ApiBearerAuth()
@UseGuards(JwtAuthGuard, OrgMemberGuard, PermissionsGuard)
@Controller('organizations/:orgId/payments')
export class PaymentsController {
  constructor(private readonly paymentsService: PaymentsService) {}

  @Post()
  @RequirePermission(Permission.MANAGE_PAYMENTS)
  @ApiOperation({
    summary:
      'Record a payment — automatically allocates to oldest unpaid invoices first',
  })
  record(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Body() dto: CreatePaymentDto,
    @CurrentUser() user: User,
  ) {
    return this.paymentsService.recordPayment(orgId, dto, user);
  }

  @Get()
  @RequirePermission(Permission.MANAGE_PAYMENTS, Permission.VIEW_OWN_DATA)
  @ApiOperation({
    summary:
      'List payments — filterable by tenantId, method, date range; searchable by reference or tenant name',
  })
  findAll(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Query() query: QueryPaymentsDto,
    @CurrentUser() user: User,
  ) {
    return this.paymentsService.findAll(orgId, query, user);
  }

  @Get(':paymentId')
  @RequirePermission(Permission.MANAGE_PAYMENTS, Permission.VIEW_OWN_DATA)
  @ApiOperation({ summary: 'Get a payment with all invoice allocations' })
  findOne(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('paymentId', ParseIntPipe) paymentId: number,
  ) {
    return this.paymentsService.findOne(orgId, paymentId);
  }

  @Delete(':paymentId')
  @RequirePermission(Permission.MANAGE_PAYMENTS)
  @ApiOperation({
    summary: 'Delete a payment and reverse invoice statuses (owner only)',
  })
  remove(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('paymentId', ParseIntPipe) paymentId: number,
    @CurrentUser() user: User,
  ) {
    return this.paymentsService.remove(orgId, paymentId, user);
  }
}

// ── Tenant balance ─────────────────────────────────────────────────────────

@ApiTags('payments')
@ApiBearerAuth()
@UseGuards(JwtAuthGuard, OrgMemberGuard, PermissionsGuard)
@Controller('organizations/:orgId/tenants/:tenantId/balance')
export class TenantBalanceController {
  constructor(private readonly paymentsService: PaymentsService) {}

  @Get()
  @RequirePermission(Permission.MANAGE_PAYMENTS, Permission.VIEW_OWN_DATA)
  @ApiOperation({
    summary:
      'Get tenant balance summary (invoiced, paid, outstanding, overdue)',
  })
  getBalance(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('tenantId', ParseIntPipe) tenantId: number,
  ) {
    return this.paymentsService.getTenantBalance(orgId, tenantId);
  }
}

import {
  BadRequestException,
  ForbiddenException,
  Injectable,
  NotFoundException,
} from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { DataSource, Repository } from 'typeorm';
import { Payment } from './entities/payment.entity';
import { PaymentAllocation } from './entities/payment-allocation.entity';
import { Invoice } from '../invoices/entities/invoice.entity';
import { CreatePaymentDto } from './dto/create-payment.dto';
import { QueryPaymentsDto } from './dto/query-payments.dto';
import { User } from '../users/entities/user.entity';
import { InvoiceStatus, OrgUserRole } from '../common/enums';
import { SortOrder } from '../common/dto/pagination-query.dto';

@Injectable()
export class PaymentsService {
  constructor(
    @InjectRepository(Payment)
    private readonly paymentRepo: Repository<Payment>,
    @InjectRepository(PaymentAllocation)
    private readonly allocationRepo: Repository<PaymentAllocation>,
    @InjectRepository(Invoice)
    private readonly invoiceRepo: Repository<Invoice>,
    private readonly dataSource: DataSource,
  ) {}

  async recordPayment(orgId: number, dto: CreatePaymentDto, recordedBy: User): Promise<Payment> {
    return this.dataSource.transaction(async (manager) => {
      const payment = manager.create(Payment, {
        ...dto,
        organizationId: orgId,
        recordedById: recordedBy.id,
      });
      const savedPayment = await manager.save(Payment, payment);

      // Allocate to oldest unpaid/partial invoices first
      let remaining = Number(dto.amount);
      const unpaidInvoices = await manager.find(Invoice, {
        where: { tenantId: dto.tenantId, organizationId: orgId },
        order: { dueDate: 'ASC' },
      });

      const allocatable = unpaidInvoices.filter(
        (inv) => inv.status !== InvoiceStatus.PAID,
      );

      for (const invoice of allocatable) {
        if (remaining <= 0) break;

        const alreadyPaid = await manager
          .createQueryBuilder(PaymentAllocation, 'pa')
          .select('COALESCE(SUM(pa.allocatedAmount), 0)', 'total')
          .where('pa.invoiceId = :id', { id: invoice.id })
          .getRawOne();

        const alreadyPaidAmount = Number(alreadyPaid?.total ?? 0);
        const outstanding = Number(invoice.amount) - alreadyPaidAmount;
        if (outstanding <= 0) continue;

        const allocate = Math.min(remaining, outstanding);
        remaining -= allocate;

        const allocation = manager.create(PaymentAllocation, {
          paymentId: savedPayment.id,
          invoiceId: invoice.id,
          allocatedAmount: allocate,
        });
        await manager.save(PaymentAllocation, allocation);

        // Update invoice status
        const newPaid = alreadyPaidAmount + allocate;
        if (newPaid >= Number(invoice.amount)) {
          invoice.status = InvoiceStatus.PAID;
        } else {
          invoice.status = InvoiceStatus.PARTIAL;
        }
        await manager.save(Invoice, invoice);
      }

      return savedPayment;
    });
  }

  async findAll(orgId: number, query: QueryPaymentsDto, requestingUser: User) {
    const {
      page = 1,
      limit = 20,
      search,
      tenantId,
      method,
      dateFrom,
      dateTo,
      sortBy = 'paymentDate',
      sortOrder = SortOrder.DESC,
    } = query;

    const role = requestingUser.organizationUsers?.find((ou) => ou.organizationId === orgId)?.role;

    const qb = this.paymentRepo
      .createQueryBuilder('payment')
      .leftJoinAndSelect('payment.tenant', 'tenant')
      .leftJoinAndSelect('payment.recordedBy', 'recordedBy')
      .where('payment.organizationId = :orgId', { orgId })
      .skip((page - 1) * limit)
      .take(limit)
      .orderBy(`payment.${sortBy}`, sortOrder);

    if (role === OrgUserRole.TENANT) {
      qb.andWhere('payment.tenantId = :tenantId', { tenantId: requestingUser.id });
    } else {
      if (tenantId) qb.andWhere('payment.tenantId = :tenantId', { tenantId });
    }

    if (method) qb.andWhere('payment.method = :method', { method });
    if (dateFrom) qb.andWhere('payment.paymentDate >= :dateFrom', { dateFrom });
    if (dateTo) qb.andWhere('payment.paymentDate <= :dateTo', { dateTo });

    if (search) {
      qb.andWhere(
        '(payment.reference ILIKE :search OR tenant.name ILIKE :search OR tenant.email ILIKE :search)',
        { search: `%${search}%` },
      );
    }

    const [items, total] = await qb.getManyAndCount();
    return { data: items, total, page, limit };
  }

  async findOne(orgId: number, paymentId: number): Promise<Payment> {
    const payment = await this.paymentRepo.findOne({
      where: { id: paymentId, organizationId: orgId },
      relations: ['tenant', 'recordedBy', 'paymentAllocations', 'paymentAllocations.invoice'],
    });
    if (!payment) throw new NotFoundException('Payment not found');
    return payment;
  }

  async remove(orgId: number, paymentId: number, user: User): Promise<void> {
    const role = user.organizationUsers?.find((ou) => ou.organizationId === orgId)?.role;
    if (role !== OrgUserRole.OWNER) {
      throw new ForbiddenException('Only the owner can delete payments');
    }

    await this.dataSource.transaction(async (manager) => {
      const payment = await manager.findOne(Payment, {
        where: { id: paymentId, organizationId: orgId },
        relations: ['paymentAllocations'],
      });
      if (!payment) throw new NotFoundException('Payment not found');

      // Reverse invoice statuses for affected invoices
      const affectedInvoiceIds = payment.paymentAllocations.map((pa) => pa.invoiceId);
      await manager.delete(PaymentAllocation, { paymentId });
      await manager.remove(Payment, payment);

      for (const invoiceId of affectedInvoiceIds) {
        const invoice = await manager.findOne(Invoice, {
          where: { id: invoiceId },
          relations: ['paymentAllocations'],
        });
        if (!invoice) continue;

        const totalPaid = invoice.paymentAllocations.reduce(
          (sum, pa) => sum + Number(pa.allocatedAmount),
          0,
        );
        if (totalPaid <= 0) {
          invoice.status = new Date(invoice.dueDate) < new Date()
            ? InvoiceStatus.OVERDUE
            : InvoiceStatus.PENDING;
        } else if (totalPaid >= Number(invoice.amount)) {
          invoice.status = InvoiceStatus.PAID;
        } else {
          invoice.status = InvoiceStatus.PARTIAL;
        }
        await manager.save(Invoice, invoice);
      }
    });
  }

  async getTenantBalance(orgId: number, tenantId: number) {
    const invoiceStats = await this.invoiceRepo
      .createQueryBuilder('invoice')
      .select('SUM(invoice.amount)', 'totalInvoiced')
      .addSelect(
        `SUM(CASE WHEN invoice.status = 'OVERDUE' THEN invoice.amount ELSE 0 END)`,
        'totalOverdue',
      )
      .addSelect(
        `SUM(CASE WHEN invoice.status IN ('PENDING','PARTIAL','OVERDUE') THEN invoice.amount ELSE 0 END)`,
        'totalOutstanding',
      )
      .where('invoice.organizationId = :orgId', { orgId })
      .andWhere('invoice.tenantId = :tenantId', { tenantId })
      .getRawOne();

    const paymentStats = await this.paymentRepo
      .createQueryBuilder('payment')
      .select('SUM(payment.amount)', 'totalPaid')
      .where('payment.organizationId = :orgId', { orgId })
      .andWhere('payment.tenantId = :tenantId', { tenantId })
      .getRawOne();

    return {
      tenantId,
      totalInvoiced: Number(invoiceStats?.totalInvoiced ?? 0),
      totalPaid: Number(paymentStats?.totalPaid ?? 0),
      totalOutstanding: Number(invoiceStats?.totalOutstanding ?? 0),
      totalOverdue: Number(invoiceStats?.totalOverdue ?? 0),
    };
  }
}

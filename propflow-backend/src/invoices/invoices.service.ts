import {
  BadRequestException,
  Injectable,
  NotFoundException,
} from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { Invoice } from './entities/invoice.entity';
import { Lease } from '../leases/entities/lease.entity';
import { CreateInvoiceDto } from './dto/create-invoice.dto';
import { UpdateInvoiceDto } from './dto/update-invoice.dto';
import { QueryInvoicesDto } from './dto/query-invoices.dto';
import { User } from '../users/entities/user.entity';
import { InvoiceStatus, LeaseStatus, OrgUserRole, PaymentFrequency } from '../common/enums';
import { SortOrder } from '../common/dto/pagination-query.dto';

@Injectable()
export class InvoicesService {
  constructor(
    @InjectRepository(Invoice)
    private readonly invoiceRepo: Repository<Invoice>,
    @InjectRepository(Lease)
    private readonly leaseRepo: Repository<Lease>,
  ) {}

  async create(orgId: number, dto: CreateInvoiceDto): Promise<Invoice> {
    const lease = await this.leaseRepo.findOne({
      where: { id: dto.leaseId, organizationId: orgId },
    });
    if (!lease) throw new NotFoundException('Lease not found in this organization');

    const invoice = this.invoiceRepo.create({
      ...dto,
      organizationId: orgId,
      tenantId: lease.tenantId,
      unitId: lease.unitId,
    });
    return this.invoiceRepo.save(invoice);
  }

  async generateForActiveLeases(orgId: number): Promise<{ generated: number }> {
    const activeLeases = await this.leaseRepo.find({
      where: { organizationId: orgId, status: LeaseStatus.ACTIVE },
    });

    const today = new Date();
    let generated = 0;

    for (const lease of activeLeases) {
      const periodStart = new Date(today.getFullYear(), today.getMonth(), 1);
      const periodEnd = new Date(today.getFullYear(), today.getMonth() + 1, 0);
      const dueDate = new Date(today.getFullYear(), today.getMonth(), 5);

      const existing = await this.invoiceRepo.findOne({
        where: {
          leaseId: lease.id,
          periodStart: periodStart.toISOString().split('T')[0],
        },
      });
      if (existing) continue;

      const invoice = this.invoiceRepo.create({
        organizationId: orgId,
        leaseId: lease.id,
        tenantId: lease.tenantId,
        unitId: lease.unitId,
        amount: lease.rentAmount,
        dueDate: dueDate.toISOString().split('T')[0],
        periodStart: periodStart.toISOString().split('T')[0],
        periodEnd: periodEnd.toISOString().split('T')[0],
      });
      await this.invoiceRepo.save(invoice);
      generated++;
    }

    return { generated };
  }

  async findAll(orgId: number, query: QueryInvoicesDto, requestingUser: User) {
    const {
      page = 1,
      limit = 20,
      search,
      status,
      tenantId,
      leaseId,
      unitId,
      propertyId,
      dueDateFrom,
      dueDateTo,
      sortBy = 'dueDate',
      sortOrder = SortOrder.DESC,
    } = query;

    const role = requestingUser.organizationUsers?.find((ou) => ou.organizationId === orgId)?.role;

    const qb = this.invoiceRepo
      .createQueryBuilder('invoice')
      .leftJoinAndSelect('invoice.tenant', 'tenant')
      .leftJoinAndSelect('invoice.unit', 'unit')
      .leftJoinAndSelect('unit.property', 'property')
      .where('invoice.organizationId = :orgId', { orgId })
      .skip((page - 1) * limit)
      .take(limit)
      .orderBy(`invoice.${sortBy}`, sortOrder);

    if (role === OrgUserRole.TENANT) {
      qb.andWhere('invoice.tenantId = :tenantId', { tenantId: requestingUser.id });
    } else {
      if (tenantId) qb.andWhere('invoice.tenantId = :tenantId', { tenantId });
    }

    if (status) qb.andWhere('invoice.status = :status', { status });
    if (leaseId) qb.andWhere('invoice.leaseId = :leaseId', { leaseId });
    if (unitId) qb.andWhere('invoice.unitId = :unitId', { unitId });
    if (propertyId) qb.andWhere('unit.propertyId = :propertyId', { propertyId });
    if (dueDateFrom) qb.andWhere('invoice.dueDate >= :dueDateFrom', { dueDateFrom });
    if (dueDateTo) qb.andWhere('invoice.dueDate <= :dueDateTo', { dueDateTo });

    if (search) {
      qb.andWhere(
        '(tenant.name ILIKE :search OR tenant.email ILIKE :search OR unit.unitNumber ILIKE :search)',
        { search: `%${search}%` },
      );
    }

    const [items, total] = await qb.getManyAndCount();
    return { data: items, total, page, limit };
  }

  async findOne(orgId: number, invoiceId: number): Promise<Invoice> {
    const invoice = await this.invoiceRepo.findOne({
      where: { id: invoiceId, organizationId: orgId },
      relations: ['tenant', 'unit', 'unit.property', 'lease', 'paymentAllocations'],
    });
    if (!invoice) throw new NotFoundException('Invoice not found');
    return invoice;
  }

  async update(orgId: number, invoiceId: number, dto: UpdateInvoiceDto): Promise<Invoice> {
    const invoice = await this.findOne(orgId, invoiceId);
    Object.assign(invoice, dto);
    return this.invoiceRepo.save(invoice);
  }

  async markOverdueBatch(orgId: number): Promise<{ updated: number }> {
    const today = new Date().toISOString().split('T')[0];
    const result = await this.invoiceRepo
      .createQueryBuilder()
      .update(Invoice)
      .set({ status: InvoiceStatus.OVERDUE })
      .where('organizationId = :orgId', { orgId })
      .andWhere('status IN (:...statuses)', { statuses: [InvoiceStatus.PENDING, InvoiceStatus.PARTIAL] })
      .andWhere('dueDate < :today', { today })
      .execute();

    return { updated: result.affected ?? 0 };
  }

  async recalculateStatus(invoiceId: number): Promise<void> {
    const invoice = await this.invoiceRepo.findOne({
      where: { id: invoiceId },
      relations: ['paymentAllocations'],
    });
    if (!invoice) return;

    const paidAmount = invoice.paymentAllocations.reduce(
      (sum, pa) => sum + Number(pa.allocatedAmount),
      0,
    );

    if (paidAmount <= 0) {
      invoice.status = new Date(invoice.dueDate) < new Date()
        ? InvoiceStatus.OVERDUE
        : InvoiceStatus.PENDING;
    } else if (paidAmount >= Number(invoice.amount)) {
      invoice.status = InvoiceStatus.PAID;
    } else {
      invoice.status = InvoiceStatus.PARTIAL;
    }

    await this.invoiceRepo.save(invoice);
  }
}

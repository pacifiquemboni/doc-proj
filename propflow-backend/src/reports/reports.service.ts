import { Injectable } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { Property } from '../properties/entities/property.entity';
import { Unit } from '../units/entities/unit.entity';
import { Lease } from '../leases/entities/lease.entity';
import { Invoice } from '../invoices/entities/invoice.entity';
import { Payment } from '../payments/entities/payment.entity';
import { MaintenanceRequest } from '../maintenance/entities/maintenance-request.entity';
import { QueryReportsDto } from './dto/query-reports.dto';
import { InvoiceStatus, LeaseStatus, MaintenanceStatus, UnitStatus } from '../common/enums';

@Injectable()
export class ReportsService {
  constructor(
    @InjectRepository(Property)
    private readonly propertyRepo: Repository<Property>,
    @InjectRepository(Unit)
    private readonly unitRepo: Repository<Unit>,
    @InjectRepository(Lease)
    private readonly leaseRepo: Repository<Lease>,
    @InjectRepository(Invoice)
    private readonly invoiceRepo: Repository<Invoice>,
    @InjectRepository(Payment)
    private readonly paymentRepo: Repository<Payment>,
    @InjectRepository(MaintenanceRequest)
    private readonly maintenanceRepo: Repository<MaintenanceRequest>,
  ) {}

  async getDashboard(orgId: number) {
    const [
      totalProperties,
      totalUnits,
      vacantUnits,
      occupiedUnits,
      activeLeases,
      expiringLeases,
      invoiceStats,
      maintenanceStats,
      recentPaymentsTotal,
    ] = await Promise.all([
      this.propertyRepo.count({ where: { organizationId: orgId } }),
      this.unitRepo.count({ where: { organizationId: orgId } }),
      this.unitRepo.count({ where: { organizationId: orgId, status: UnitStatus.VACANT } }),
      this.unitRepo.count({ where: { organizationId: orgId, status: UnitStatus.OCCUPIED } }),
      this.leaseRepo.count({ where: { organizationId: orgId, status: LeaseStatus.ACTIVE } }),
      this.getExpiringLeasesCount(orgId, 30),
      this.invoiceRepo
        .createQueryBuilder('inv')
        .select('SUM(inv.amount)', 'total')
        .addSelect(`SUM(CASE WHEN inv.status = 'OVERDUE' THEN inv.amount ELSE 0 END)`, 'overdue')
        .addSelect(`SUM(CASE WHEN inv.status IN ('PENDING','PARTIAL','OVERDUE') THEN inv.amount ELSE 0 END)`, 'outstanding')
        .addSelect(`COUNT(CASE WHEN inv.status = 'OVERDUE' THEN 1 END)`, 'overdueCount')
        .where('inv.organizationId = :orgId', { orgId })
        .getRawOne(),
      this.maintenanceRepo
        .createQueryBuilder('mr')
        .select(`COUNT(CASE WHEN mr.status = 'PENDING' THEN 1 END)`, 'pending')
        .addSelect(`COUNT(CASE WHEN mr.status = 'IN_PROGRESS' THEN 1 END)`, 'inProgress')
        .where('mr.organizationId = :orgId', { orgId })
        .getRawOne(),
      this.getMonthlyCollection(orgId),
    ]);

    const occupancyRate = totalUnits > 0 ? Math.round((occupiedUnits / totalUnits) * 100) : 0;

    return {
      properties: { total: totalProperties },
      units: {
        total: totalUnits,
        vacant: vacantUnits,
        occupied: occupiedUnits,
        occupancyRate: `${occupancyRate}%`,
      },
      leases: {
        active: activeLeases,
        expiringIn30Days: expiringLeases,
      },
      financials: {
        totalOutstanding: Number(invoiceStats?.outstanding ?? 0),
        totalOverdue: Number(invoiceStats?.overdue ?? 0),
        overdueInvoiceCount: Number(invoiceStats?.overdueCount ?? 0),
        collectedThisMonth: recentPaymentsTotal,
      },
      maintenance: {
        pending: Number(maintenanceStats?.pending ?? 0),
        inProgress: Number(maintenanceStats?.inProgress ?? 0),
      },
    };
  }

  async getIncomeReport(orgId: number, query: QueryReportsDto) {
    const { propertyId, dateFrom, dateTo } = query;

    const qb = this.paymentRepo
      .createQueryBuilder('payment')
      .leftJoin('payment.paymentAllocations', 'pa')
      .leftJoin('pa.invoice', 'invoice')
      .leftJoin('invoice.unit', 'unit')
      .leftJoin('unit.property', 'property')
      .select('SUM(payment.amount)', 'totalCollected')
      .addSelect('COUNT(DISTINCT payment.id)', 'paymentCount')
      .addSelect('COUNT(DISTINCT payment.tenantId)', 'uniqueTenants')
      .where('payment.organizationId = :orgId', { orgId });

    if (propertyId) qb.andWhere('unit.propertyId = :propertyId', { propertyId });
    if (dateFrom) qb.andWhere('payment.paymentDate >= :dateFrom', { dateFrom });
    if (dateTo) qb.andWhere('payment.paymentDate <= :dateTo', { dateTo });

    const summary = await qb.getRawOne();

    // Monthly breakdown
    const monthlyQb = this.paymentRepo
      .createQueryBuilder('payment')
      .select(`TO_CHAR(payment.paymentDate, 'YYYY-MM')`, 'month')
      .addSelect('SUM(payment.amount)', 'collected')
      .addSelect('COUNT(*)', 'count')
      .where('payment.organizationId = :orgId', { orgId })
      .groupBy(`TO_CHAR(payment.paymentDate, 'YYYY-MM')`)
      .orderBy('month', 'ASC');

    if (dateFrom) monthlyQb.andWhere('payment.paymentDate >= :dateFrom', { dateFrom });
    if (dateTo) monthlyQb.andWhere('payment.paymentDate <= :dateTo', { dateTo });

    const monthly = await monthlyQb.getRawMany();

    return {
      summary: {
        totalCollected: Number(summary?.totalCollected ?? 0),
        paymentCount: Number(summary?.paymentCount ?? 0),
        uniqueTenants: Number(summary?.uniqueTenants ?? 0),
      },
      monthly: monthly.map((m) => ({
        month: m.month,
        collected: Number(m.collected),
        count: Number(m.count),
      })),
    };
  }

  async getOutstandingReport(orgId: number, query: QueryReportsDto) {
    const { propertyId, tenantId } = query;

    const qb = this.invoiceRepo
      .createQueryBuilder('invoice')
      .leftJoinAndSelect('invoice.tenant', 'tenant')
      .leftJoinAndSelect('invoice.unit', 'unit')
      .leftJoinAndSelect('unit.property', 'property')
      .where('invoice.organizationId = :orgId', { orgId })
      .andWhere(`invoice.status IN ('PENDING','PARTIAL','OVERDUE')`);

    if (propertyId) qb.andWhere('unit.propertyId = :propertyId', { propertyId });
    if (tenantId) qb.andWhere('invoice.tenantId = :tenantId', { tenantId });

    const invoices = await qb
      .select('tenant.id', 'tenantId')
      .addSelect('tenant.name', 'tenantName')
      .addSelect('tenant.email', 'tenantEmail')
      .addSelect('SUM(invoice.amount)', 'totalOutstanding')
      .addSelect(`SUM(CASE WHEN invoice.status = 'OVERDUE' THEN invoice.amount ELSE 0 END)`, 'totalOverdue')
      .addSelect('COUNT(*)', 'invoiceCount')
      .groupBy('tenant.id')
      .addGroupBy('tenant.name')
      .addGroupBy('tenant.email')
      .orderBy('totalOutstanding', 'DESC')
      .getRawMany();

    const totalOutstanding = invoices.reduce((sum, t) => sum + Number(t.totalOutstanding), 0);
    const totalOverdue = invoices.reduce((sum, t) => sum + Number(t.totalOverdue), 0);

    return {
      summary: { totalOutstanding, totalOverdue, tenantCount: invoices.length },
      tenants: invoices.map((t) => ({
        tenantId: t.tenantId,
        tenantName: t.tenantName,
        tenantEmail: t.tenantEmail,
        totalOutstanding: Number(t.totalOutstanding),
        totalOverdue: Number(t.totalOverdue),
        invoiceCount: Number(t.invoiceCount),
      })),
    };
  }

  async getOccupancyReport(orgId: number, query: QueryReportsDto) {
    const { propertyId } = query;

    const qb = this.propertyRepo
      .createQueryBuilder('property')
      .leftJoin('property.units', 'unit')
      .select('property.id', 'propertyId')
      .addSelect('property.name', 'propertyName')
      .addSelect('COUNT(unit.id)', 'totalUnits')
      .addSelect(`COUNT(CASE WHEN unit.status = 'OCCUPIED' THEN 1 END)`, 'occupiedUnits')
      .addSelect(`COUNT(CASE WHEN unit.status = 'VACANT' THEN 1 END)`, 'vacantUnits')
      .addSelect(`COUNT(CASE WHEN unit.status = 'MAINTENANCE' THEN 1 END)`, 'maintenanceUnits')
      .where('property.organizationId = :orgId', { orgId })
      .groupBy('property.id')
      .addGroupBy('property.name')
      .orderBy('property.name', 'ASC');

    if (propertyId) qb.andWhere('property.id = :propertyId', { propertyId });

    const properties = await qb.getRawMany();

    return properties.map((p) => {
      const total = Number(p.totalUnits);
      const occupied = Number(p.occupiedUnits);
      return {
        propertyId: p.propertyId,
        propertyName: p.propertyName,
        totalUnits: total,
        occupiedUnits: occupied,
        vacantUnits: Number(p.vacantUnits),
        maintenanceUnits: Number(p.maintenanceUnits),
        occupancyRate: total > 0 ? `${Math.round((occupied / total) * 100)}%` : '0%',
      };
    });
  }

  private async getExpiringLeasesCount(orgId: number, withinDays: number): Promise<number> {
    const futureDate = new Date();
    futureDate.setDate(futureDate.getDate() + withinDays);
    return this.leaseRepo
      .createQueryBuilder('lease')
      .where('lease.organizationId = :orgId', { orgId })
      .andWhere('lease.status = :status', { status: LeaseStatus.ACTIVE })
      .andWhere('lease.endDate <= :futureDate', {
        futureDate: futureDate.toISOString().split('T')[0],
      })
      .getCount();
  }

  private async getMonthlyCollection(orgId: number): Promise<number> {
    const now = new Date();
    const firstDay = new Date(now.getFullYear(), now.getMonth(), 1).toISOString().split('T')[0];
    const lastDay = new Date(now.getFullYear(), now.getMonth() + 1, 0).toISOString().split('T')[0];
    const result = await this.paymentRepo
      .createQueryBuilder('payment')
      .select('SUM(payment.amount)', 'total')
      .where('payment.organizationId = :orgId', { orgId })
      .andWhere('payment.paymentDate >= :firstDay', { firstDay })
      .andWhere('payment.paymentDate <= :lastDay', { lastDay })
      .getRawOne();
    return Number(result?.total ?? 0);
  }
}

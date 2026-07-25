export enum OrgType {
  INDIVIDUAL = 'INDIVIDUAL',
  COMPANY = 'COMPANY',
}

export enum OrgStatus {
  ACTIVE = 'ACTIVE',
  SUSPENDED = 'SUSPENDED',
}

export enum OrgUserRole {
  OWNER = 'OWNER',
  MANAGER = 'MANAGER',
  TENANT = 'TENANT',
  MAINTENANCE = 'MAINTENANCE',
}

export enum OrgUserStatus {
  ACTIVE = 'ACTIVE',
  INVITED = 'INVITED',
  SUSPENDED = 'SUSPENDED',
}

export enum InvitationStatus {
  PENDING = 'PENDING',
  ACCEPTED = 'ACCEPTED',
  EXPIRED = 'EXPIRED',
}

export enum SystemRole {
  SUPER_ADMIN = 'SUPER_ADMIN',
  USER = 'USER',
}

// ── Properties ───────────────────────────────────────────────────────────────

export enum PropertyType {
  RESIDENTIAL = 'RESIDENTIAL',
  COMMERCIAL = 'COMMERCIAL',
}

export enum LeasingModel {
  PREDEFINED_UNITS = 'PREDEFINED_UNITS',
  AREA_ALLOCATION = 'AREA_ALLOCATION',
  HYBRID = 'HYBRID',
}

export enum PropertyStatus {
  ACTIVE = 'ACTIVE',
  INACTIVE = 'INACTIVE',
}

// ── Units ────────────────────────────────────────────────────────────────────

// ── Units ────────────────────────────────────────────────────────────────────

export enum UnitStatus {
  VACANT = 'VACANT',
  OCCUPIED = 'OCCUPIED',
  MAINTENANCE = 'MAINTENANCE',
}

// ── Leases ───────────────────────────────────────────────────────────────────

export enum PaymentFrequency {
  DAILY = 'DAILY',
  WEEKLY = 'WEEKLY',
  MONTHLY = 'MONTHLY',
  BI_MONTHLY = 'BI_MONTHLY',
  QUARTERLY = 'QUARTERLY',
}

export enum LeaseStatus {
  PENDING = 'PENDING',
  ACTIVE = 'ACTIVE',
  EXPIRED = 'EXPIRED',
  TERMINATED = 'TERMINATED',
}

// ── Documents ────────────────────────────────────────────────────────────────

export enum DocumentStatus {
  UPLOADING = 'UPLOADING',
  READY = 'READY',
  FAILED = 'FAILED',
  DELETED = 'DELETED',
}

// ── Invoices ─────────────────────────────────────────────────────────────────

export enum InvoiceStatus {
  PENDING = 'PENDING',
  PARTIAL = 'PARTIAL',
  PAID = 'PAID',
  OVERDUE = 'OVERDUE',
}

// ── Payments ─────────────────────────────────────────────────────────────────

export enum PaymentMethod {
  CASH = 'CASH',
  BANK = 'BANK',
  MOBILE_MONEY = 'MOBILE_MONEY',
}

// ── Maintenance ──────────────────────────────────────────────────────────────

export enum MaintenanceStatus {
  PENDING = 'PENDING',
  IN_PROGRESS = 'IN_PROGRESS',
  COMPLETED = 'COMPLETED',
  CANCELLED = 'CANCELLED',
}

export enum MaintenancePriority {
  LOW = 'LOW',
  MEDIUM = 'MEDIUM',
  HIGH = 'HIGH',
  URGENT = 'URGENT',
}

// ── Notifications ─────────────────────────────────────────────────────────────

export enum NotificationType {
  RENT_DUE = 'RENT_DUE',
  OVERDUE_PAYMENT = 'OVERDUE_PAYMENT',
  LEASE_EXPIRY = 'LEASE_EXPIRY',
  MAINTENANCE_UPDATE = 'MAINTENANCE_UPDATE',
  PAYMENT_RECEIVED = 'PAYMENT_RECEIVED',
  GENERAL = 'GENERAL',
}

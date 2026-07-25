import { MigrationInterface, QueryRunner } from 'typeorm';

export class PropertySchema1778529751569 implements MigrationInterface {
  name = 'PropertySchema1778529751569';

  public async up(queryRunner: QueryRunner): Promise<void> {
    // ── Properties ────────────────────────────────────────────────────────────
    await queryRunner.query(
      `CREATE TYPE "public"."properties_type_enum" AS ENUM('RESIDENTIAL', 'COMMERCIAL')`,
    );
    await queryRunner.query(
      `CREATE TYPE "public"."properties_status_enum" AS ENUM('ACTIVE', 'INACTIVE')`,
    );
    await queryRunner.query(`
      CREATE TABLE "properties" (
        "id" SERIAL NOT NULL,
        "uuid" uuid NOT NULL DEFAULT uuid_generate_v4(),
        "organizationId" integer NOT NULL,
        "name" character varying NOT NULL,
        "address" character varying NOT NULL,
        "city" character varying NOT NULL,
        "description" character varying,
        "type" "public"."properties_type_enum" NOT NULL,
        "status" "public"."properties_status_enum" NOT NULL DEFAULT 'ACTIVE',
        "createdById" integer,
        "createdAt" TIMESTAMP NOT NULL DEFAULT now(),
        "updatedAt" TIMESTAMP NOT NULL DEFAULT now(),
        CONSTRAINT "UQ_properties_uuid" UNIQUE ("uuid"),
        CONSTRAINT "PK_properties" PRIMARY KEY ("id")
      )
    `);
    await queryRunner.query(
      `ALTER TABLE "properties" ADD CONSTRAINT "FK_properties_organization" FOREIGN KEY ("organizationId") REFERENCES "organizations"("id") ON DELETE CASCADE`,
    );
    await queryRunner.query(
      `ALTER TABLE "properties" ADD CONSTRAINT "FK_properties_createdBy" FOREIGN KEY ("createdById") REFERENCES "users"("id") ON DELETE SET NULL`,
    );

    // ── Units ─────────────────────────────────────────────────────────────────
    await queryRunner.query(
      `CREATE TYPE "public"."units_type_enum" AS ENUM('APARTMENT', 'ROOM', 'HOUSE', 'STUDIO', 'OFFICE', 'SHOP')`,
    );
    await queryRunner.query(
      `CREATE TYPE "public"."units_status_enum" AS ENUM('VACANT', 'OCCUPIED', 'MAINTENANCE')`,
    );
    await queryRunner.query(`
      CREATE TABLE "units" (
        "id" SERIAL NOT NULL,
        "uuid" uuid NOT NULL DEFAULT uuid_generate_v4(),
        "propertyId" integer NOT NULL,
        "organizationId" integer NOT NULL,
        "unitNumber" character varying NOT NULL,
        "floor" character varying,
        "description" character varying,
        "type" "public"."units_type_enum" NOT NULL,
        "status" "public"."units_status_enum" NOT NULL DEFAULT 'VACANT',
        "size" numeric(10,2),
        "baseRent" numeric(12,2),
        "createdAt" TIMESTAMP NOT NULL DEFAULT now(),
        "updatedAt" TIMESTAMP NOT NULL DEFAULT now(),
        CONSTRAINT "UQ_units_uuid" UNIQUE ("uuid"),
        CONSTRAINT "PK_units" PRIMARY KEY ("id")
      )
    `);
    await queryRunner.query(
      `ALTER TABLE "units" ADD CONSTRAINT "FK_units_property" FOREIGN KEY ("propertyId") REFERENCES "properties"("id") ON DELETE CASCADE`,
    );
    await queryRunner.query(
      `ALTER TABLE "units" ADD CONSTRAINT "FK_units_organization" FOREIGN KEY ("organizationId") REFERENCES "organizations"("id") ON DELETE CASCADE`,
    );

    // ── Leases ────────────────────────────────────────────────────────────────
    await queryRunner.query(
      `CREATE TYPE "public"."leases_paymentfrequency_enum" AS ENUM('MONTHLY', 'BI_MONTHLY', 'QUARTERLY')`,
    );
    await queryRunner.query(
      `CREATE TYPE "public"."leases_status_enum" AS ENUM('PENDING', 'ACTIVE', 'EXPIRED', 'TERMINATED')`,
    );
    await queryRunner.query(`
      CREATE TABLE "leases" (
        "id" SERIAL NOT NULL,
        "uuid" uuid NOT NULL DEFAULT uuid_generate_v4(),
        "organizationId" integer NOT NULL,
        "unitId" integer NOT NULL,
        "tenantId" integer NOT NULL,
        "startDate" date NOT NULL,
        "endDate" date NOT NULL,
        "rentAmount" numeric(12,2) NOT NULL,
        "depositAmount" numeric(12,2) NOT NULL DEFAULT 0,
        "paymentFrequency" "public"."leases_paymentfrequency_enum" NOT NULL DEFAULT 'MONTHLY',
        "status" "public"."leases_status_enum" NOT NULL DEFAULT 'PENDING',
        "notes" character varying,
        "createdById" integer,
        "createdAt" TIMESTAMP NOT NULL DEFAULT now(),
        "updatedAt" TIMESTAMP NOT NULL DEFAULT now(),
        CONSTRAINT "UQ_leases_uuid" UNIQUE ("uuid"),
        CONSTRAINT "PK_leases" PRIMARY KEY ("id")
      )
    `);
    await queryRunner.query(
      `ALTER TABLE "leases" ADD CONSTRAINT "FK_leases_organization" FOREIGN KEY ("organizationId") REFERENCES "organizations"("id") ON DELETE CASCADE`,
    );
    await queryRunner.query(
      `ALTER TABLE "leases" ADD CONSTRAINT "FK_leases_unit" FOREIGN KEY ("unitId") REFERENCES "units"("id") ON DELETE RESTRICT`,
    );
    await queryRunner.query(
      `ALTER TABLE "leases" ADD CONSTRAINT "FK_leases_tenant" FOREIGN KEY ("tenantId") REFERENCES "users"("id") ON DELETE RESTRICT`,
    );
    await queryRunner.query(
      `ALTER TABLE "leases" ADD CONSTRAINT "FK_leases_createdBy" FOREIGN KEY ("createdById") REFERENCES "users"("id") ON DELETE SET NULL`,
    );

    // ── Invoices ──────────────────────────────────────────────────────────────
    await queryRunner.query(
      `CREATE TYPE "public"."invoices_status_enum" AS ENUM('PENDING', 'PARTIAL', 'PAID', 'OVERDUE')`,
    );
    await queryRunner.query(`
      CREATE TABLE "invoices" (
        "id" SERIAL NOT NULL,
        "uuid" uuid NOT NULL DEFAULT uuid_generate_v4(),
        "organizationId" integer NOT NULL,
        "leaseId" integer NOT NULL,
        "tenantId" integer NOT NULL,
        "unitId" integer NOT NULL,
        "amount" numeric(12,2) NOT NULL,
        "dueDate" date NOT NULL,
        "periodStart" date NOT NULL,
        "periodEnd" date NOT NULL,
        "status" "public"."invoices_status_enum" NOT NULL DEFAULT 'PENDING',
        "notes" character varying,
        "createdAt" TIMESTAMP NOT NULL DEFAULT now(),
        "updatedAt" TIMESTAMP NOT NULL DEFAULT now(),
        CONSTRAINT "UQ_invoices_uuid" UNIQUE ("uuid"),
        CONSTRAINT "PK_invoices" PRIMARY KEY ("id")
      )
    `);
    await queryRunner.query(
      `ALTER TABLE "invoices" ADD CONSTRAINT "FK_invoices_organization" FOREIGN KEY ("organizationId") REFERENCES "organizations"("id") ON DELETE CASCADE`,
    );
    await queryRunner.query(
      `ALTER TABLE "invoices" ADD CONSTRAINT "FK_invoices_lease" FOREIGN KEY ("leaseId") REFERENCES "leases"("id") ON DELETE CASCADE`,
    );
    await queryRunner.query(
      `ALTER TABLE "invoices" ADD CONSTRAINT "FK_invoices_tenant" FOREIGN KEY ("tenantId") REFERENCES "users"("id") ON DELETE RESTRICT`,
    );
    await queryRunner.query(
      `ALTER TABLE "invoices" ADD CONSTRAINT "FK_invoices_unit" FOREIGN KEY ("unitId") REFERENCES "units"("id") ON DELETE RESTRICT`,
    );

    // ── Payments ──────────────────────────────────────────────────────────────
    await queryRunner.query(
      `CREATE TYPE "public"."payments_method_enum" AS ENUM('CASH', 'BANK', 'MOBILE_MONEY')`,
    );
    await queryRunner.query(`
      CREATE TABLE "payments" (
        "id" SERIAL NOT NULL,
        "uuid" uuid NOT NULL DEFAULT uuid_generate_v4(),
        "organizationId" integer NOT NULL,
        "tenantId" integer NOT NULL,
        "amount" numeric(12,2) NOT NULL,
        "paymentDate" date NOT NULL,
        "method" "public"."payments_method_enum" NOT NULL,
        "reference" character varying,
        "notes" character varying,
        "recordedById" integer NOT NULL,
        "createdAt" TIMESTAMP NOT NULL DEFAULT now(),
        "updatedAt" TIMESTAMP NOT NULL DEFAULT now(),
        CONSTRAINT "UQ_payments_uuid" UNIQUE ("uuid"),
        CONSTRAINT "PK_payments" PRIMARY KEY ("id")
      )
    `);
    await queryRunner.query(
      `ALTER TABLE "payments" ADD CONSTRAINT "FK_payments_organization" FOREIGN KEY ("organizationId") REFERENCES "organizations"("id") ON DELETE CASCADE`,
    );
    await queryRunner.query(
      `ALTER TABLE "payments" ADD CONSTRAINT "FK_payments_tenant" FOREIGN KEY ("tenantId") REFERENCES "users"("id") ON DELETE RESTRICT`,
    );
    await queryRunner.query(
      `ALTER TABLE "payments" ADD CONSTRAINT "FK_payments_recordedBy" FOREIGN KEY ("recordedById") REFERENCES "users"("id") ON DELETE RESTRICT`,
    );

    // ── Payment Allocations ───────────────────────────────────────────────────
    await queryRunner.query(`
      CREATE TABLE "payment_allocations" (
        "id" SERIAL NOT NULL,
        "paymentId" integer NOT NULL,
        "invoiceId" integer NOT NULL,
        "allocatedAmount" numeric(12,2) NOT NULL,
        "createdAt" TIMESTAMP NOT NULL DEFAULT now(),
        CONSTRAINT "PK_payment_allocations" PRIMARY KEY ("id")
      )
    `);
    await queryRunner.query(
      `ALTER TABLE "payment_allocations" ADD CONSTRAINT "FK_payment_allocations_payment" FOREIGN KEY ("paymentId") REFERENCES "payments"("id") ON DELETE CASCADE`,
    );
    await queryRunner.query(
      `ALTER TABLE "payment_allocations" ADD CONSTRAINT "FK_payment_allocations_invoice" FOREIGN KEY ("invoiceId") REFERENCES "invoices"("id") ON DELETE CASCADE`,
    );

    // ── Maintenance Requests ──────────────────────────────────────────────────
    await queryRunner.query(
      `CREATE TYPE "public"."maintenance_requests_priority_enum" AS ENUM('LOW', 'MEDIUM', 'HIGH', 'URGENT')`,
    );
    await queryRunner.query(
      `CREATE TYPE "public"."maintenance_requests_status_enum" AS ENUM('PENDING', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED')`,
    );
    await queryRunner.query(`
      CREATE TABLE "maintenance_requests" (
        "id" SERIAL NOT NULL,
        "uuid" uuid NOT NULL DEFAULT uuid_generate_v4(),
        "organizationId" integer NOT NULL,
        "propertyId" integer NOT NULL,
        "unitId" integer NOT NULL,
        "requestedById" integer NOT NULL,
        "assignedToId" integer,
        "title" character varying NOT NULL,
        "description" text NOT NULL,
        "priority" "public"."maintenance_requests_priority_enum" NOT NULL DEFAULT 'MEDIUM',
        "status" "public"."maintenance_requests_status_enum" NOT NULL DEFAULT 'PENDING',
        "cost" numeric(12,2),
        "notes" text,
        "completedAt" TIMESTAMP,
        "createdAt" TIMESTAMP NOT NULL DEFAULT now(),
        "updatedAt" TIMESTAMP NOT NULL DEFAULT now(),
        CONSTRAINT "UQ_maintenance_requests_uuid" UNIQUE ("uuid"),
        CONSTRAINT "PK_maintenance_requests" PRIMARY KEY ("id")
      )
    `);
    await queryRunner.query(
      `ALTER TABLE "maintenance_requests" ADD CONSTRAINT "FK_maintenance_requests_organization" FOREIGN KEY ("organizationId") REFERENCES "organizations"("id") ON DELETE CASCADE`,
    );
    await queryRunner.query(
      `ALTER TABLE "maintenance_requests" ADD CONSTRAINT "FK_maintenance_requests_property" FOREIGN KEY ("propertyId") REFERENCES "properties"("id") ON DELETE RESTRICT`,
    );
    await queryRunner.query(
      `ALTER TABLE "maintenance_requests" ADD CONSTRAINT "FK_maintenance_requests_unit" FOREIGN KEY ("unitId") REFERENCES "units"("id") ON DELETE RESTRICT`,
    );
    await queryRunner.query(
      `ALTER TABLE "maintenance_requests" ADD CONSTRAINT "FK_maintenance_requests_requestedBy" FOREIGN KEY ("requestedById") REFERENCES "users"("id") ON DELETE RESTRICT`,
    );
    await queryRunner.query(
      `ALTER TABLE "maintenance_requests" ADD CONSTRAINT "FK_maintenance_requests_assignedTo" FOREIGN KEY ("assignedToId") REFERENCES "users"("id") ON DELETE SET NULL`,
    );

    // ── Notifications ─────────────────────────────────────────────────────────
    await queryRunner.query(
      `CREATE TYPE "public"."notifications_type_enum" AS ENUM('RENT_DUE', 'OVERDUE_PAYMENT', 'LEASE_EXPIRY', 'MAINTENANCE_UPDATE', 'PAYMENT_RECEIVED', 'GENERAL')`,
    );
    await queryRunner.query(`
      CREATE TABLE "notifications" (
        "id" SERIAL NOT NULL,
        "uuid" uuid NOT NULL DEFAULT uuid_generate_v4(),
        "organizationId" integer NOT NULL,
        "userId" integer NOT NULL,
        "type" "public"."notifications_type_enum" NOT NULL,
        "title" character varying NOT NULL,
        "message" text NOT NULL,
        "isRead" boolean NOT NULL DEFAULT false,
        "relatedEntityType" character varying,
        "relatedEntityId" integer,
        "createdAt" TIMESTAMP NOT NULL DEFAULT now(),
        CONSTRAINT "UQ_notifications_uuid" UNIQUE ("uuid"),
        CONSTRAINT "PK_notifications" PRIMARY KEY ("id")
      )
    `);
    await queryRunner.query(
      `ALTER TABLE "notifications" ADD CONSTRAINT "FK_notifications_organization" FOREIGN KEY ("organizationId") REFERENCES "organizations"("id") ON DELETE CASCADE`,
    );
    await queryRunner.query(
      `ALTER TABLE "notifications" ADD CONSTRAINT "FK_notifications_user" FOREIGN KEY ("userId") REFERENCES "users"("id") ON DELETE CASCADE`,
    );

    // ── Indexes ───────────────────────────────────────────────────────────────
    await queryRunner.query(
      `CREATE INDEX "IDX_properties_org" ON "properties" ("organizationId")`,
    );
    await queryRunner.query(
      `CREATE INDEX "IDX_units_property" ON "units" ("propertyId")`,
    );
    await queryRunner.query(
      `CREATE INDEX "IDX_units_org" ON "units" ("organizationId")`,
    );
    await queryRunner.query(
      `CREATE INDEX "IDX_leases_org" ON "leases" ("organizationId")`,
    );
    await queryRunner.query(
      `CREATE INDEX "IDX_leases_tenant" ON "leases" ("tenantId")`,
    );
    await queryRunner.query(
      `CREATE INDEX "IDX_leases_unit" ON "leases" ("unitId")`,
    );
    await queryRunner.query(
      `CREATE INDEX "IDX_invoices_org" ON "invoices" ("organizationId")`,
    );
    await queryRunner.query(
      `CREATE INDEX "IDX_invoices_tenant" ON "invoices" ("tenantId")`,
    );
    await queryRunner.query(
      `CREATE INDEX "IDX_invoices_lease" ON "invoices" ("leaseId")`,
    );
    await queryRunner.query(
      `CREATE INDEX "IDX_invoices_status" ON "invoices" ("status")`,
    );
    await queryRunner.query(
      `CREATE INDEX "IDX_payments_org" ON "payments" ("organizationId")`,
    );
    await queryRunner.query(
      `CREATE INDEX "IDX_payments_tenant" ON "payments" ("tenantId")`,
    );
    await queryRunner.query(
      `CREATE INDEX "IDX_notifications_user" ON "notifications" ("userId")`,
    );
    await queryRunner.query(
      `CREATE INDEX "IDX_notifications_org_read" ON "notifications" ("organizationId", "isRead")`,
    );
  }

  public async down(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query(`DROP TABLE "notifications"`);
    await queryRunner.query(`DROP TYPE "public"."notifications_type_enum"`);
    await queryRunner.query(`DROP TABLE "maintenance_requests"`);
    await queryRunner.query(
      `DROP TYPE "public"."maintenance_requests_status_enum"`,
    );
    await queryRunner.query(
      `DROP TYPE "public"."maintenance_requests_priority_enum"`,
    );
    await queryRunner.query(`DROP TABLE "payment_allocations"`);
    await queryRunner.query(`DROP TABLE "payments"`);
    await queryRunner.query(`DROP TYPE "public"."payments_method_enum"`);
    await queryRunner.query(`DROP TABLE "invoices"`);
    await queryRunner.query(`DROP TYPE "public"."invoices_status_enum"`);
    await queryRunner.query(`DROP TABLE "leases"`);
    await queryRunner.query(`DROP TYPE "public"."leases_status_enum"`);
    await queryRunner.query(
      `DROP TYPE "public"."leases_paymentfrequency_enum"`,
    );
    await queryRunner.query(`DROP TABLE "units"`);
    await queryRunner.query(`DROP TYPE "public"."units_status_enum"`);
    await queryRunner.query(`DROP TYPE "public"."units_type_enum"`);
    await queryRunner.query(`DROP TABLE "properties"`);
    await queryRunner.query(`DROP TYPE "public"."properties_status_enum"`);
    await queryRunner.query(`DROP TYPE "public"."properties_type_enum"`);
  }
}

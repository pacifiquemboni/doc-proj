import { MigrationInterface, QueryRunner } from 'typeorm';

export class UnitCategoryAndPaymentFrequency1778529751572
  implements MigrationInterface
{
  name = 'UnitCategoryAndPaymentFrequency1778529751572';

  public async up(queryRunner: QueryRunner): Promise<void> {
    // Add DAILY and WEEKLY to the existing payment frequency enum (used by leases)
    // ADD VALUE is irreversible in PostgreSQL — down migration cannot remove them
    await queryRunner.query(
      `ALTER TYPE "public"."leases_paymentfrequency_enum" ADD VALUE IF NOT EXISTS 'DAILY'`,
    );
    await queryRunner.query(
      `ALTER TYPE "public"."leases_paymentfrequency_enum" ADD VALUE IF NOT EXISTS 'WEEKLY'`,
    );

    // Create unit_categories table
    await queryRunner.query(`
      CREATE TABLE "unit_categories" (
        "id"             SERIAL PRIMARY KEY,
        "uuid"           uuid NOT NULL DEFAULT gen_random_uuid(),
        "organizationId" integer NOT NULL,
        "name"           varchar NOT NULL,
        "description"    varchar,
        "createdAt"      TIMESTAMP NOT NULL DEFAULT now(),
        "updatedAt"      TIMESTAMP NOT NULL DEFAULT now(),
        CONSTRAINT "UQ_unit_categories_uuid" UNIQUE ("uuid"),
        CONSTRAINT "UQ_unit_categories_org_name" UNIQUE ("organizationId", "name"),
        CONSTRAINT "FK_unit_categories_org"
          FOREIGN KEY ("organizationId") REFERENCES "organizations"("id") ON DELETE CASCADE
      )
    `);

    // Drop the old hardcoded type column from units
    await queryRunner.query(`ALTER TABLE "units" DROP COLUMN "type"`);
    await queryRunner.query(`DROP TYPE IF EXISTS "public"."units_type_enum"`);

    // Add unitCategoryId (nullable FK — existing units have no category yet)
    await queryRunner.query(`
      ALTER TABLE "units"
        ADD COLUMN "unitCategoryId" integer,
        ADD CONSTRAINT "FK_units_unit_category"
          FOREIGN KEY ("unitCategoryId") REFERENCES "unit_categories"("id") ON DELETE SET NULL
    `);

    // Add paymentFrequency as free-form varchar (orgs define their own billing cycle labels)
    await queryRunner.query(`
      ALTER TABLE "units" ADD COLUMN "paymentFrequency" varchar NOT NULL DEFAULT 'Monthly'
    `);
    await queryRunner.query(
      `ALTER TABLE "units" ALTER COLUMN "paymentFrequency" DROP DEFAULT`,
    );
  }

  public async down(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query(`ALTER TABLE "units" DROP COLUMN "paymentFrequency"`);

    await queryRunner.query(
      `ALTER TABLE "units" DROP CONSTRAINT "FK_units_unit_category"`,
    );
    await queryRunner.query(`ALTER TABLE "units" DROP COLUMN "unitCategoryId"`);

    // Restore the old type column
    await queryRunner.query(`
      CREATE TYPE "public"."units_type_enum"
        AS ENUM('APARTMENT', 'ROOM', 'HOUSE', 'STUDIO', 'OFFICE', 'SHOP')
    `);
    await queryRunner.query(`
      ALTER TABLE "units"
        ADD COLUMN "type" "public"."units_type_enum" NOT NULL DEFAULT 'APARTMENT'
    `);
    await queryRunner.query(
      `ALTER TABLE "units" ALTER COLUMN "type" DROP DEFAULT`,
    );

    await queryRunner.query(`DROP TABLE "unit_categories"`);

    // Note: DAILY and WEEKLY cannot be removed from leases_paymentfrequency_enum in PostgreSQL
  }
}

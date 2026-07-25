import { MigrationInterface, QueryRunner } from 'typeorm';

export class SystemSettings1778529751573 implements MigrationInterface {
  name = 'SystemSettings1778529751573';

  public async up(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query(`
      CREATE TABLE "billing_frequencies" (
        "id"         SERIAL PRIMARY KEY,
        "uuid"       uuid NOT NULL DEFAULT gen_random_uuid(),
        "value"      varchar NOT NULL,
        "label"      varchar NOT NULL,
        "isActive"   boolean NOT NULL DEFAULT true,
        "sortOrder"  integer NOT NULL DEFAULT 0,
        "createdAt"  TIMESTAMP NOT NULL DEFAULT now(),
        "updatedAt"  TIMESTAMP NOT NULL DEFAULT now(),
        CONSTRAINT "UQ_billing_frequencies_uuid"  UNIQUE ("uuid"),
        CONSTRAINT "UQ_billing_frequencies_value" UNIQUE ("value")
      )
    `);
  }

  public async down(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query(`DROP TABLE "billing_frequencies"`);
  }
}

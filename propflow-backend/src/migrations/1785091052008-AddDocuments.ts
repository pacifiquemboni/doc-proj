import { MigrationInterface, QueryRunner } from 'typeorm';

export class AddDocuments1785091052008 implements MigrationInterface {
  name = 'AddDocuments1785091052008';

  public async up(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query(
      `CREATE TYPE "public"."documents_status_enum" AS ENUM('UPLOADING', 'READY', 'FAILED', 'DELETED')`,
    );
    await queryRunner.query(`
      CREATE TABLE "documents" (
        "id" SERIAL NOT NULL,
        "uuid" uuid NOT NULL DEFAULT uuid_generate_v4(),
        "docSignId" character varying NOT NULL,
        "organizationId" integer NOT NULL,
        "propertyId" integer NOT NULL,
        "unitId" integer,
        "leaseId" integer,
        "originalName" character varying NOT NULL,
        "mimeType" character varying NOT NULL,
        "fileSize" bigint NOT NULL,
        "status" "public"."documents_status_enum" NOT NULL DEFAULT 'READY',
        "uploadedById" integer NOT NULL,
        "createdAt" TIMESTAMP NOT NULL DEFAULT now(),
        "updatedAt" TIMESTAMP NOT NULL DEFAULT now(),
        CONSTRAINT "UQ_documents_uuid" UNIQUE ("uuid"),
        CONSTRAINT "UQ_documents_docSignId" UNIQUE ("docSignId"),
        CONSTRAINT "PK_documents" PRIMARY KEY ("id")
      )
    `);

    await queryRunner.query(
      `ALTER TABLE "documents" ADD CONSTRAINT "FK_documents_organization" FOREIGN KEY ("organizationId") REFERENCES "organizations"("id") ON DELETE CASCADE`,
    );
    await queryRunner.query(
      `ALTER TABLE "documents" ADD CONSTRAINT "FK_documents_property" FOREIGN KEY ("propertyId") REFERENCES "properties"("id") ON DELETE CASCADE`,
    );
    await queryRunner.query(
      `ALTER TABLE "documents" ADD CONSTRAINT "FK_documents_unit" FOREIGN KEY ("unitId") REFERENCES "units"("id") ON DELETE SET NULL`,
    );
    await queryRunner.query(
      `ALTER TABLE "documents" ADD CONSTRAINT "FK_documents_lease" FOREIGN KEY ("leaseId") REFERENCES "leases"("id") ON DELETE SET NULL`,
    );
    await queryRunner.query(
      `ALTER TABLE "documents" ADD CONSTRAINT "FK_documents_uploadedBy" FOREIGN KEY ("uploadedById") REFERENCES "users"("id") ON DELETE RESTRICT`,
    );

    await queryRunner.query(`CREATE INDEX "IDX_documents_org" ON "documents" ("organizationId")`);
    await queryRunner.query(`CREATE INDEX "IDX_documents_property" ON "documents" ("propertyId")`);
    await queryRunner.query(`CREATE INDEX "IDX_documents_unit" ON "documents" ("unitId")`);
    await queryRunner.query(`CREATE INDEX "IDX_documents_lease" ON "documents" ("leaseId")`);
  }

  public async down(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query(`DROP INDEX "public"."IDX_documents_lease"`);
    await queryRunner.query(`DROP INDEX "public"."IDX_documents_unit"`);
    await queryRunner.query(`DROP INDEX "public"."IDX_documents_property"`);
    await queryRunner.query(`DROP INDEX "public"."IDX_documents_org"`);

    await queryRunner.query(`ALTER TABLE "documents" DROP CONSTRAINT "FK_documents_uploadedBy"`);
    await queryRunner.query(`ALTER TABLE "documents" DROP CONSTRAINT "FK_documents_lease"`);
    await queryRunner.query(`ALTER TABLE "documents" DROP CONSTRAINT "FK_documents_unit"`);
    await queryRunner.query(`ALTER TABLE "documents" DROP CONSTRAINT "FK_documents_property"`);
    await queryRunner.query(`ALTER TABLE "documents" DROP CONSTRAINT "FK_documents_organization"`);

    await queryRunner.query(`DROP TABLE "documents"`);
    await queryRunner.query(`DROP TYPE "public"."documents_status_enum"`);
  }
}

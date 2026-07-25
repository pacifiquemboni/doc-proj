import { MigrationInterface, QueryRunner } from 'typeorm';

export class PropertyLeasingModelRefactor1778529751571
  implements MigrationInterface
{
  name = 'PropertyLeasingModelRefactor1778529751571';

  public async up(queryRunner: QueryRunner): Promise<void> {
    // Rename enum values (requires PostgreSQL 10+)
    await queryRunner.query(
      `ALTER TYPE "public"."properties_rentalstructure_enum" RENAME VALUE 'UNIT_BASED' TO 'PREDEFINED_UNITS'`,
    );
    await queryRunner.query(
      `ALTER TYPE "public"."properties_rentalstructure_enum" RENAME VALUE 'AREA_BASED' TO 'AREA_ALLOCATION'`,
    );
    await queryRunner.query(
      `ALTER TYPE "public"."properties_rentalstructure_enum" RENAME VALUE 'MIXED' TO 'HYBRID'`,
    );

    // Rename enum type to match new column name
    await queryRunner.query(
      `ALTER TYPE "public"."properties_rentalstructure_enum" RENAME TO "properties_leasingmodel_enum"`,
    );

    // Rename column
    await queryRunner.query(
      `ALTER TABLE "properties" RENAME COLUMN "rentalStructure" TO "leasingModel"`,
    );

    // Add totalUnits (nullable — only relevant for PREDEFINED_UNITS model)
    await queryRunner.query(
      `ALTER TABLE "properties" ADD COLUMN "totalUnits" integer`,
    );
  }

  public async down(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query(
      `ALTER TABLE "properties" DROP COLUMN "totalUnits"`,
    );
    await queryRunner.query(
      `ALTER TABLE "properties" RENAME COLUMN "leasingModel" TO "rentalStructure"`,
    );
    await queryRunner.query(
      `ALTER TYPE "public"."properties_leasingmodel_enum" RENAME TO "properties_rentalstructure_enum"`,
    );
    await queryRunner.query(
      `ALTER TYPE "public"."properties_rentalstructure_enum" RENAME VALUE 'HYBRID' TO 'MIXED'`,
    );
    await queryRunner.query(
      `ALTER TYPE "public"."properties_rentalstructure_enum" RENAME VALUE 'AREA_ALLOCATION' TO 'AREA_BASED'`,
    );
    await queryRunner.query(
      `ALTER TYPE "public"."properties_rentalstructure_enum" RENAME VALUE 'PREDEFINED_UNITS' TO 'UNIT_BASED'`,
    );
  }
}

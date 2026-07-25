import { MigrationInterface, QueryRunner } from 'typeorm';

export class PropertyAddRentalFields1778529751570 implements MigrationInterface {
  name = 'PropertyAddRentalFields1778529751570';

  public async up(queryRunner: QueryRunner): Promise<void> {
    // Rename type column → propertyType and align the enum type name
    await queryRunner.query(
      `ALTER TABLE "properties" RENAME COLUMN "type" TO "propertyType"`,
    );
    await queryRunner.query(
      `ALTER TYPE "public"."properties_type_enum" RENAME TO "properties_propertytype_enum"`,
    );

    // Add rentalStructure (NOT NULL — default UNIT_BASED covers any existing rows)
    await queryRunner.query(
      `CREATE TYPE "public"."properties_rentalstructure_enum" AS ENUM('UNIT_BASED', 'AREA_BASED', 'MIXED')`,
    );
    await queryRunner.query(
      `ALTER TABLE "properties" ADD COLUMN "rentalStructure" "public"."properties_rentalstructure_enum" NOT NULL DEFAULT 'UNIT_BASED'`,
    );
    // Remove the temporary default so future inserts must supply the value explicitly
    await queryRunner.query(
      `ALTER TABLE "properties" ALTER COLUMN "rentalStructure" DROP DEFAULT`,
    );

    // Add totalArea (nullable)
    await queryRunner.query(
      `ALTER TABLE "properties" ADD COLUMN "totalArea" numeric(10,2)`,
    );
  }

  public async down(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query(
      `ALTER TABLE "properties" DROP COLUMN "totalArea"`,
    );
    await queryRunner.query(
      `ALTER TABLE "properties" DROP COLUMN "rentalStructure"`,
    );
    await queryRunner.query(
      `DROP TYPE "public"."properties_rentalstructure_enum"`,
    );
    await queryRunner.query(
      `ALTER TYPE "public"."properties_propertytype_enum" RENAME TO "properties_type_enum"`,
    );
    await queryRunner.query(
      `ALTER TABLE "properties" RENAME COLUMN "propertyType" TO "type"`,
    );
  }
}

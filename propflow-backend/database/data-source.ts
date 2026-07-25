import { DataSource } from 'typeorm';
import 'dotenv/config';

/**
 * DataSource used by TypeORM CLI for migrations.
 * Run migrations with:
 *   pnpm migration:generate src/migrations/<MigrationName>
 *   pnpm migration:run
 */
export default new DataSource({
  type: 'postgres',
  url: process.env.DATABASE_URL,
  entities: [__dirname + '/../src/**/*.entity{.ts,.js}'],
  migrations: [__dirname + '/../src/migrations/*{.ts,.js}'],
  ssl: process.env.DB_SSL === 'true' ? { rejectUnauthorized: false } : false,
});

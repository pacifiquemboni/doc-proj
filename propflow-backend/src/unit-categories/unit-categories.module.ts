import { Module } from '@nestjs/common';
import { TypeOrmModule } from '@nestjs/typeorm';
import { UnitCategory } from './entities/unit-category.entity';
import { UnitCategoriesService } from './unit-categories.service';
import { UnitCategoriesController } from './unit-categories.controller';

@Module({
  imports: [TypeOrmModule.forFeature([UnitCategory])],
  controllers: [UnitCategoriesController],
  providers: [UnitCategoriesService],
  exports: [UnitCategoriesService],
})
export class UnitCategoriesModule {}

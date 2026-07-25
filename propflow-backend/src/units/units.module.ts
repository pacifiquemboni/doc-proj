import { Module } from '@nestjs/common';
import { TypeOrmModule } from '@nestjs/typeorm';
import { Unit } from './entities/unit.entity';
import { Organization } from '../organization/entities/organization.entity';
import { Property } from '../properties/entities/property.entity';
import { UnitsService } from './units.service';
import { UnitsController, OrgUnitsController } from './units.controller';

@Module({
  imports: [TypeOrmModule.forFeature([Unit, Organization, Property])],
  controllers: [UnitsController, OrgUnitsController],
  providers: [UnitsService],
  exports: [UnitsService],
})
export class UnitsModule {}

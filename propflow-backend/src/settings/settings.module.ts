import { Module } from '@nestjs/common';
import { TypeOrmModule } from '@nestjs/typeorm';
import { BillingFrequency } from './entities/billing-frequency.entity';
import { BillingFrequenciesService } from './billing-frequencies.service';
import { BillingFrequenciesController } from './billing-frequencies.controller';
import { BillingFrequenciesSeederService } from './billing-frequencies-seeder.service';
import { SettingsSeederService } from './settings-seeder.service';
import { SystemSettingsController } from './system-settings.controller';
import { SystemSettingsService } from './system-settings.service';

@Module({
  imports: [TypeOrmModule.forFeature([BillingFrequency])],
  controllers: [BillingFrequenciesController, SystemSettingsController],
  providers: [
    BillingFrequenciesService,
    SystemSettingsService,
    BillingFrequenciesSeederService,
    SettingsSeederService,
  ],
  exports: [BillingFrequenciesService, SystemSettingsService],
})
export class SettingsModule {}

import { Injectable, Logger, OnApplicationBootstrap } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { BillingFrequency } from './entities/billing-frequency.entity';

const PAYMENT_FREQUENCIES: Array<{
  value: string;
  label: string;
  sortOrder: number;
}> = [
  { value: 'HOURLY', label: 'Hourly', sortOrder: 0 },
  { value: 'DAILY', label: 'Daily', sortOrder: 1 },
  { value: 'WEEKLY', label: 'Weekly', sortOrder: 2 },
  { value: 'MONTHLY', label: 'Monthly', sortOrder: 3 },
  { value: 'BI_MONTHLY', label: 'Bi-Monthly', sortOrder: 4 },
  { value: 'QUARTERLY', label: 'Quarterly', sortOrder: 5 },
  { value: 'SEMI_ANNUALLY', label: 'Semi-Annually', sortOrder: 6 },
  { value: 'ANNUALLY', label: 'Annually', sortOrder: 7 },
];

@Injectable()
export class SettingsSeederService implements OnApplicationBootstrap {
  private readonly logger = new Logger(SettingsSeederService.name);

  constructor(
    @InjectRepository(BillingFrequency)
    private readonly repo: Repository<BillingFrequency>,
  ) {}

  async onApplicationBootstrap(): Promise<void> {
    const count = await this.repo.count();
    if (count > 0) return;

    const records = PAYMENT_FREQUENCIES.map((s) =>
      this.repo.create({ ...s, isActive: true }),
    );
    await this.repo.save(records);
    this.logger.log(`Seeded ${records.length} billing frequencies`);
  }
}

import {
  ConflictException,
  Injectable,
  NotFoundException,
} from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { BillingFrequency } from './entities/billing-frequency.entity';
import { CreateBillingFrequencyDto } from './dto/create-billing-frequency.dto';
import { UpdateBillingFrequencyDto } from './dto/update-billing-frequency.dto';

@Injectable()
export class SystemSettingsService {
  constructor(
    @InjectRepository(BillingFrequency)
    private readonly repo: Repository<BillingFrequency>,
  ) {}

  async create(dto: CreateBillingFrequencyDto): Promise<BillingFrequency> {
    const existing = await this.repo.findOne({ where: { value: dto.value } });
    if (existing) {
      throw new ConflictException(
        `Billing frequency "${dto.value}" already exists`,
      );
    }
    return this.repo.save(this.repo.create(dto));
  }

  findAll(includeInactive = false): Promise<BillingFrequency[]> {
    const where = includeInactive ? {} : { isActive: true };
    return this.repo.find({ where, order: { sortOrder: 'ASC', label: 'ASC' } });
  }

  async findOne(id: number): Promise<BillingFrequency> {
    const freq = await this.repo.findOne({ where: { id } });
    if (!freq) throw new NotFoundException('Billing frequency not found');
    return freq;
  }

  async update(
    id: number,
    dto: UpdateBillingFrequencyDto,
  ): Promise<BillingFrequency> {
    const freq = await this.findOne(id);
    Object.assign(freq, dto);
    return this.repo.save(freq);
  }

  async remove(id: number): Promise<void> {
    const freq = await this.findOne(id);
    await this.repo.remove(freq);
  }

  async toggle(id: number): Promise<BillingFrequency> {
    const freq = await this.findOne(id);
    freq.isActive = !freq.isActive;
    return this.repo.save(freq);
  }
}

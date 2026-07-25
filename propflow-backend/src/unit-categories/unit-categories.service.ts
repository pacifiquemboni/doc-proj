import {
  ConflictException,
  Injectable,
  NotFoundException,
} from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { UnitCategory } from './entities/unit-category.entity';
import { CreateUnitCategoryDto } from './dto/create-unit-category.dto';
import { UpdateUnitCategoryDto } from './dto/update-unit-category.dto';

@Injectable()
export class UnitCategoriesService {
  constructor(
    @InjectRepository(UnitCategory)
    private readonly categoryRepo: Repository<UnitCategory>,
  ) {}

  async create(orgId: number, dto: CreateUnitCategoryDto): Promise<UnitCategory> {
    const existing = await this.categoryRepo.findOne({
      where: { organizationId: orgId, name: dto.name },
    });
    if (existing) {
      throw new ConflictException(`A unit category named "${dto.name}" already exists`);
    }
    return this.categoryRepo.save(
      this.categoryRepo.create({ ...dto, organizationId: orgId }),
    );
  }

  findAll(orgId: number): Promise<UnitCategory[]> {
    return this.categoryRepo.find({
      where: { organizationId: orgId },
      order: { name: 'ASC' },
    });
  }

  async findOne(orgId: number, id: number): Promise<UnitCategory> {
    const category = await this.categoryRepo.findOne({
      where: { id, organizationId: orgId },
    });
    if (!category) throw new NotFoundException('Unit category not found');
    return category;
  }

  async update(
    orgId: number,
    id: number,
    dto: UpdateUnitCategoryDto,
  ): Promise<UnitCategory> {
    const category = await this.findOne(orgId, id);
    if (dto.name && dto.name !== category.name) {
      const conflict = await this.categoryRepo.findOne({
        where: { organizationId: orgId, name: dto.name },
      });
      if (conflict) {
        throw new ConflictException(`A unit category named "${dto.name}" already exists`);
      }
    }
    Object.assign(category, dto);
    return this.categoryRepo.save(category);
  }

  async remove(orgId: number, id: number): Promise<void> {
    const category = await this.findOne(orgId, id);
    await this.categoryRepo.remove(category);
  }
}

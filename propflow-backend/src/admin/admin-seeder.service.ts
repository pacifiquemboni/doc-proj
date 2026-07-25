import { Injectable, Logger, OnApplicationBootstrap } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import * as bcrypt from 'bcrypt';
import { ConfigService } from '@nestjs/config';
import { User } from '../users/entities/user.entity';
import { SystemRole } from '../common/enums';

@Injectable()
export class AdminSeederService implements OnApplicationBootstrap {
  private readonly logger = new Logger(AdminSeederService.name);

  constructor(
    @InjectRepository(User)
    private readonly userRepo: Repository<User>,
    private readonly configService: ConfigService,
  ) {}

  async onApplicationBootstrap(): Promise<void> {
    const existing = await this.userRepo.findOne({
      where: { systemRole: SystemRole.SUPER_ADMIN },
    });
    if (existing) return;

    const email = this.configService.get<string>('SUPER_ADMIN_EMAIL');
    const password = this.configService.get<string>('SUPER_ADMIN_PASSWORD');
    const name = this.configService.get<string>('SUPER_ADMIN_NAME') ?? 'Super Admin';

    if (!email || !password) {
      this.logger.warn(
        'SUPER_ADMIN_EMAIL or SUPER_ADMIN_PASSWORD not set — skipping super admin seeding',
      );
      return;
    }

    const passwordHash = await bcrypt.hash(password, 12);
    const admin = this.userRepo.create({
      name,
      email,
      passwordHash,
      systemRole: SystemRole.SUPER_ADMIN,
      isActive: true,
      emailVerified: true,
    });
    await this.userRepo.save(admin);
    this.logger.log(`Super admin created: ${email}`);
  }
}

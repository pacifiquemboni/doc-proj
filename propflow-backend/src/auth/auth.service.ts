import {
  BadRequestException,
  ConflictException,
  Injectable,
  NotFoundException,
  UnauthorizedException,
} from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { JwtService } from '@nestjs/jwt';
import { ConfigService } from '@nestjs/config';
import * as bcrypt from 'bcrypt';
import * as crypto from 'crypto';
import { User } from '../users/entities/user.entity';
import { RefreshToken } from './entities/refresh-token.entity';
import { PasswordResetToken } from './entities/password-reset-token.entity';
import { RegisterDto } from './dto/register.dto';
import { LoginDto } from './dto/login.dto';
import { OrgUserStatus } from '../common/enums';
import { MailService } from '../mail/mail.service';

@Injectable()
export class AuthService {
  constructor(
    @InjectRepository(User)
    private readonly userRepo: Repository<User>,
    @InjectRepository(RefreshToken)
    private readonly refreshTokenRepo: Repository<RefreshToken>,
    @InjectRepository(PasswordResetToken)
    private readonly passwordResetRepo: Repository<PasswordResetToken>,
    private readonly jwtService: JwtService,
    private readonly configService: ConfigService,
    private readonly mailService: MailService,
  ) {}

  async register(dto: RegisterDto) {
    const existing = await this.userRepo.findOne({
      where: { email: dto.email },
    });
    if (existing) {
      throw new ConflictException('Email already in use');
    }

    const passwordHash = await bcrypt.hash(dto.password, 12);
    const created = this.userRepo.create({
      name: dto.name,
      email: dto.email,
      phone: dto.phone,
      passwordHash,
    });
    const user = await this.userRepo.save(created);
    const tokens = await this.issueTokens(user);
    return { ...tokens, ...this.buildUserProfile(user), organizations: [] };
  }

  async login(dto: LoginDto) {
    const user = await this.userRepo.findOne({
      where: { email: dto.email },
      relations: ['organizationUsers', 'organizationUsers.organization'],
    });
    if (!user || !(await bcrypt.compare(dto.password, user.passwordHash))) {
      throw new UnauthorizedException('Invalid credentials');
    }
    if (!user.isActive) {
      throw new UnauthorizedException('Account is disabled');
    }
    const tokens = await this.issueTokens(user);
    return {
      ...tokens,
      ...this.buildUserProfile(user),
      organizations: this.buildOrgList(user),
    };
  }

  async refresh(rawToken: string) {
    const hashed = this.hashToken(rawToken);
    const stored = await this.refreshTokenRepo.findOne({
      where: { token: hashed, isRevoked: false },
      relations: ['user'],
    });

    if (!stored || stored.expiresAt < new Date()) {
      throw new UnauthorizedException('Invalid or expired refresh token');
    }

    // Rotate: revoke old, issue new
    stored.isRevoked = true;
    await this.refreshTokenRepo.save(stored);

    return this.issueTokens(stored.user);
  }

  async logout(rawToken: string) {
    const hashed = this.hashToken(rawToken);
    await this.refreshTokenRepo.update({ token: hashed }, { isRevoked: true });
  }

  async forgotPassword(email: string): Promise<{ message: string }> {
    const user = await this.userRepo.findOne({ where: { email } });
    // Always return the same response to prevent user enumeration
    if (!user || !user.isActive) {
      return {
        message: 'If that email is registered you will receive a reset link',
      };
    }

    // Invalidate any existing unused tokens for this user
    await this.passwordResetRepo.update(
      { userId: user.id, used: false },
      { used: true },
    );

    const rawToken = crypto.randomBytes(32).toString('hex');
    const expiresAt = new Date();
    expiresAt.setMinutes(expiresAt.getMinutes() + 30);

    const record = this.passwordResetRepo.create({
      userId: user.id,
      token: rawToken,
      expiresAt,
    });
    await this.passwordResetRepo.save(record);

    void this.mailService.sendPasswordReset({
      to: user.email,
      name: user.name,
      token: rawToken,
    });

    return {
      message: 'If that email is registered you will receive a reset link',
    };
  }

  async resetPassword(rawToken: string, newPassword: string): Promise<void> {
    const record = await this.passwordResetRepo.findOne({
      where: { token: rawToken, used: false },
    });

    if (!record) {
      throw new NotFoundException('Invalid or expired reset token');
    }
    if (record.expiresAt < new Date()) {
      record.used = true;
      await this.passwordResetRepo.save(record);
      throw new BadRequestException('Reset token has expired');
    }

    const user = await this.userRepo.findOne({ where: { id: record.userId } });
    if (!user) throw new NotFoundException('User not found');

    user.passwordHash = await bcrypt.hash(newPassword, 12);
    record.used = true;

    await this.userRepo.save(user);
    await this.passwordResetRepo.save(record);

    // Revoke all active refresh tokens so existing sessions are invalidated
    await this.refreshTokenRepo.update(
      { userId: user.id, isRevoked: false },
      { isRevoked: true },
    );
  }

  private async issueTokens(user: User) {
    const payload = { userId: user.uuid, email: user.email };

    const accessExpires = this.configService.get<string>(
      'JWT_ACCESS_EXPIRES',
      '15m',
    );
    const accessToken = this.jwtService.sign(payload, {
      secret: this.configService.get<string>('JWT_ACCESS_SECRET'),
      expiresIn: accessExpires as any,
    });

    const rawRefresh = crypto.randomBytes(40).toString('hex');
    const hashedRefresh = this.hashToken(rawRefresh);

    const expiresAt = new Date();
    const days = parseInt(
      this.configService
        .get<string>('JWT_REFRESH_EXPIRES', '7d')
        .replace('d', ''),
      10,
    );
    expiresAt.setDate(expiresAt.getDate() + days);

    const refreshToken = this.refreshTokenRepo.create({
      userId: user.id,
      token: hashedRefresh,
      expiresAt,
    });
    await this.refreshTokenRepo.save(refreshToken);

    return { accessToken, refreshToken: rawRefresh };
  }

  private hashToken(token: string): string {
    return crypto.createHash('sha256').update(token).digest('hex');
  }

  private buildUserProfile(user: User) {
    return {
      user: {
        id: user.uuid,
        name: user.name,
        email: user.email,
        phone: user.phone ?? null,
        systemRole: user.systemRole,
      },
    };
  }

  private buildOrgList(user: User) {
    return (user.organizationUsers ?? [])
      .filter((ou) => ou.status === OrgUserStatus.ACTIVE)
      .map((ou) => ({
        id: ou.organizationId,
        name: ou.organization?.name ?? null,
        type: ou.organization?.type ?? null,
        orgStatus: ou.organization?.status ?? null,
        role: ou.role,
        memberStatus: ou.status,
        joinedAt: ou.joinedAt,
      }));
  }
}

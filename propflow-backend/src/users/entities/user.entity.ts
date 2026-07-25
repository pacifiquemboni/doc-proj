import { PasswordResetToken } from '../../auth/entities/password-reset-token.entity';
import { RefreshToken } from '../../auth/entities/refresh-token.entity';
import { OrganizationUser } from '../../organization/entities/organization-user.entity';
import {
  Column,
  CreateDateColumn,
  Entity,
  Generated,
  OneToMany,
  PrimaryGeneratedColumn,
  UpdateDateColumn,
} from 'typeorm';
import { SystemRole } from '../../common/enums';

@Entity('users')
export class User {
  @PrimaryGeneratedColumn()
  id!: number;

  @Generated('uuid')
  @Column({ unique: true })
  uuid!: string;

  @Column()
  name!: string;

  @Column({ unique: true })
  email!: string;

  @Column({ nullable: true })
  phone!: string;

  @Column()
  passwordHash!: string;

  @Column({ default: true })
  isActive!: boolean;

  @Column({ default: false })
  emailVerified!: boolean;

  @Column({
    type: 'enum',
    enum: SystemRole,
    default: SystemRole.USER,
  })
  systemRole!: SystemRole;

  @OneToMany(() => OrganizationUser, (ou) => ou.user)
  organizationUsers!: OrganizationUser[];

  @OneToMany(() => RefreshToken, (rt) => rt.user)
  refreshTokens!: RefreshToken[];

  @OneToMany(() => PasswordResetToken, (prt) => prt.user)
  passwordResetTokens!: PasswordResetToken[];

  @CreateDateColumn()
  createdAt!: Date;

  @UpdateDateColumn()
  updatedAt!: Date;
}

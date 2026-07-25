import {
  Column,
  Entity,
  JoinColumn,
  ManyToOne,
  PrimaryGeneratedColumn,
  Unique,
} from 'typeorm';
import { OrgUserRole, OrgUserStatus } from '../../common/enums';
import { User } from '../../users/entities/user.entity';
import { Organization } from './organization.entity';

@Entity('organization_users')
@Unique(['userId', 'organizationId'])
export class OrganizationUser {
  @PrimaryGeneratedColumn()
  id!: number;

  @Column()
  userId!: number;

  @ManyToOne(() => User, (user) => user.organizationUsers, {
    onDelete: 'CASCADE',
  })
  @JoinColumn({ name: 'userId' })
  user!: User;

  @Column()
  organizationId!: number;

  @ManyToOne(() => Organization, (org) => org.organizationUsers, {
    onDelete: 'CASCADE',
  })
  @JoinColumn({ name: 'organizationId' })
  organization!: Organization;

  @Column({ type: 'enum', enum: OrgUserRole })
  role!: OrgUserRole;

  @Column({
    type: 'enum',
    enum: OrgUserStatus,
    default: OrgUserStatus.INVITED,
  })
  status!: OrgUserStatus;

  @Column({ type: 'timestamptz', default: () => 'NOW()' })
  joinedAt!: Date;
}

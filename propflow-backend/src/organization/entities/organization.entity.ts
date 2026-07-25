import {
  Column,
  CreateDateColumn,
  Entity,
  Generated,
  JoinColumn,
  ManyToOne,
  OneToMany,
  PrimaryGeneratedColumn,
  UpdateDateColumn,
} from 'typeorm';
import { OrgStatus, OrgType } from '../../common/enums';
import { OrganizationUser } from './organization-user.entity';
import { Invitation } from '../../auth/entities/invitation.entity';

@Entity('organizations')
export class Organization {
  @PrimaryGeneratedColumn()
  id!: number;

  @Generated('uuid')
  @Column({ unique: true })
  uuid!: string;

  @Column()
  name!: string;

  @Column({ type: 'enum', enum: OrgType })
  type!: OrgType;

  @Column({ type: 'enum', enum: OrgStatus, default: OrgStatus.ACTIVE })
  status!: OrgStatus;

  @Column({ nullable: true })
  createdById!: number;

  @ManyToOne('User', { nullable: true, onDelete: 'SET NULL' })
  @JoinColumn({ name: 'createdById' })
  createdBy!: any;

  @OneToMany(() => OrganizationUser, (ou) => ou.organization)
  organizationUsers!: OrganizationUser[];

  @OneToMany(() => Invitation, (inv) => inv.organization)
  invitations!: Invitation[];

  @CreateDateColumn()
  createdAt!: Date;

  @UpdateDateColumn()
  updatedAt!: Date;
}

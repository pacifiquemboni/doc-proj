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
import { LeaseStatus, PaymentFrequency } from '../../common/enums';
import { Unit } from '../../units/entities/unit.entity';
import { User } from '../../users/entities/user.entity';
import { Organization } from '../../organization/entities/organization.entity';

@Entity('leases')
export class Lease {
  @PrimaryGeneratedColumn()
  id!: number;

  @Generated('uuid')
  @Column({ unique: true })
  uuid!: string;

  @Column()
  organizationId!: number;

  @ManyToOne(() => Organization, { onDelete: 'CASCADE' })
  @JoinColumn({ name: 'organizationId' })
  organization!: Organization;

  @Column()
  unitId!: number;

  @ManyToOne(() => Unit, (u) => u.leases, { onDelete: 'RESTRICT' })
  @JoinColumn({ name: 'unitId' })
  unit!: Unit;

  @Column()
  tenantId!: number;

  @ManyToOne(() => User, { onDelete: 'RESTRICT' })
  @JoinColumn({ name: 'tenantId' })
  tenant!: User;

  @Column({ type: 'date' })
  startDate!: string;

  @Column({ type: 'date' })
  endDate!: string;

  @Column({ type: 'numeric', precision: 12, scale: 2 })
  rentAmount!: number;

  @Column({ type: 'numeric', precision: 12, scale: 2, default: 0 })
  depositAmount!: number;

  @Column({ type: 'enum', enum: PaymentFrequency, default: PaymentFrequency.MONTHLY })
  paymentFrequency!: PaymentFrequency;

  @Column({ type: 'enum', enum: LeaseStatus, default: LeaseStatus.PENDING })
  status!: LeaseStatus;

  @Column({ nullable: true })
  notes!: string;

  @Column({ nullable: true })
  createdById!: number;

  @ManyToOne(() => User, { nullable: true, onDelete: 'SET NULL' })
  @JoinColumn({ name: 'createdById' })
  createdBy!: User;

  @OneToMany('Invoice', (inv: any) => inv.lease)
  invoices!: any[];

  @CreateDateColumn()
  createdAt!: Date;

  @UpdateDateColumn()
  updatedAt!: Date;
}

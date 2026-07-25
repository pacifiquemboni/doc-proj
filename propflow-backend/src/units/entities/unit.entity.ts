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
import { UnitStatus } from '../../common/enums';
import { Property } from '../../properties/entities/property.entity';
import { Organization } from '../../organization/entities/organization.entity';
import { UnitCategory } from '../../unit-categories/entities/unit-category.entity';

@Entity('units')
export class Unit {
  @PrimaryGeneratedColumn()
  id!: number;

  @Generated('uuid')
  @Column({ unique: true })
  uuid!: string;

  @Column()
  propertyId!: number;

  @ManyToOne(() => Property, (p) => p.units, { onDelete: 'CASCADE' })
  @JoinColumn({ name: 'propertyId' })
  property!: Property;

  @Column()
  organizationId!: number;

  @ManyToOne(() => Organization, { onDelete: 'CASCADE' })
  @JoinColumn({ name: 'organizationId' })
  organization!: Organization;

  @Column()
  unitNumber!: string;

  @Column({ nullable: true })
  floor!: string;

  @Column({ nullable: true })
  description!: string;

  @Column({ nullable: true })
  unitCategoryId!: number | null;

  @ManyToOne(() => UnitCategory, { nullable: true, onDelete: 'SET NULL' })
  @JoinColumn({ name: 'unitCategoryId' })
  unitCategory!: UnitCategory | null;

  @Column()
  paymentFrequency!: string;

  @Column({ type: 'enum', enum: UnitStatus, default: UnitStatus.VACANT })
  status!: UnitStatus;

  @Column({ type: 'numeric', precision: 10, scale: 2, nullable: true })
  size!: number;

  @Column({ type: 'numeric', precision: 12, scale: 2, nullable: true })
  baseRent!: number;

  @OneToMany('Lease', (lease: any) => lease.unit)
  leases!: any[];

  @OneToMany('MaintenanceRequest', (mr: any) => mr.unit)
  maintenanceRequests!: any[];

  @CreateDateColumn()
  createdAt!: Date;

  @UpdateDateColumn()
  updatedAt!: Date;
}

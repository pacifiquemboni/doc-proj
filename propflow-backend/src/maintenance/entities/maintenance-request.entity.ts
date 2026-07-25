import {
  Column,
  CreateDateColumn,
  Entity,
  Generated,
  JoinColumn,
  ManyToOne,
  PrimaryGeneratedColumn,
  UpdateDateColumn,
} from 'typeorm';
import { MaintenancePriority, MaintenanceStatus } from '../../common/enums';
import { Property } from '../../properties/entities/property.entity';
import { Unit } from '../../units/entities/unit.entity';
import { User } from '../../users/entities/user.entity';
import { Organization } from '../../organization/entities/organization.entity';

@Entity('maintenance_requests')
export class MaintenanceRequest {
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
  propertyId!: number;

  @ManyToOne(() => Property, { onDelete: 'RESTRICT' })
  @JoinColumn({ name: 'propertyId' })
  property!: Property;

  @Column()
  unitId!: number;

  @ManyToOne(() => Unit, (u) => u.maintenanceRequests, { onDelete: 'RESTRICT' })
  @JoinColumn({ name: 'unitId' })
  unit!: Unit;

  @Column()
  requestedById!: number;

  @ManyToOne(() => User, { onDelete: 'RESTRICT' })
  @JoinColumn({ name: 'requestedById' })
  requestedBy!: User;

  @Column({ nullable: true })
  assignedToId!: number;

  @ManyToOne(() => User, { nullable: true, onDelete: 'SET NULL' })
  @JoinColumn({ name: 'assignedToId' })
  assignedTo!: User;

  @Column()
  title!: string;

  @Column({ type: 'text' })
  description!: string;

  @Column({ type: 'enum', enum: MaintenancePriority, default: MaintenancePriority.MEDIUM })
  priority!: MaintenancePriority;

  @Column({ type: 'enum', enum: MaintenanceStatus, default: MaintenanceStatus.PENDING })
  status!: MaintenanceStatus;

  @Column({ type: 'numeric', precision: 12, scale: 2, nullable: true })
  cost!: number;

  @Column({ type: 'text', nullable: true })
  notes!: string;

  @Column({ nullable: true })
  completedAt!: Date;

  @CreateDateColumn()
  createdAt!: Date;

  @UpdateDateColumn()
  updatedAt!: Date;
}

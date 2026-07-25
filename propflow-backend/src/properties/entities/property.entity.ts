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
import { LeasingModel, PropertyStatus, PropertyType } from '../../common/enums';
import { Organization } from '../../organization/entities/organization.entity';
import { User } from '../../users/entities/user.entity';

@Entity('properties')
export class Property {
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
  name!: string;

  @Column()
  address!: string;

  @Column()
  city!: string;

  @Column({ nullable: true })
  description!: string;

  @Column({ type: 'enum', enum: PropertyType })
  propertyType!: PropertyType;

  @Column({ type: 'enum', enum: LeasingModel })
  leasingModel!: LeasingModel;

  @Column({ type: 'int', nullable: true })
  totalUnits!: number | null;

  @Column({ type: 'numeric', precision: 10, scale: 2, nullable: true })
  totalArea!: number | null;

  @Column({
    type: 'enum',
    enum: PropertyStatus,
    default: PropertyStatus.ACTIVE,
  })
  status!: PropertyStatus;

  @Column({ nullable: true })
  createdById!: number;

  @ManyToOne(() => User, { nullable: true, onDelete: 'SET NULL' })
  @JoinColumn({ name: 'createdById' })
  createdBy!: User;

  @OneToMany('Unit', (unit: any) => unit.property)
  units!: any[];

  @CreateDateColumn()
  createdAt!: Date;

  @UpdateDateColumn()
  updatedAt!: Date;
}

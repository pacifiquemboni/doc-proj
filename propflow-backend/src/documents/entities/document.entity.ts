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
import { DocumentStatus } from '../../common/enums';
import { Organization } from '../../organization/entities/organization.entity';
import { Property } from '../../properties/entities/property.entity';
import { Unit } from '../../units/entities/unit.entity';
import { Lease } from '../../leases/entities/lease.entity';
import { User } from '../../users/entities/user.entity';

@Entity('documents')
export class PropertyDocument {
  @PrimaryGeneratedColumn()
  id!: number;

  @Generated('uuid')
  @Column({ unique: true })
  uuid!: string;

  // doc-sign's document id — the file and its pages/signing state live there.
  @Column({ unique: true })
  docSignId!: string;

  @Column()
  organizationId!: number;

  @ManyToOne(() => Organization, { onDelete: 'CASCADE' })
  @JoinColumn({ name: 'organizationId' })
  organization!: Organization;

  @Column()
  propertyId!: number;

  @ManyToOne(() => Property, { onDelete: 'CASCADE' })
  @JoinColumn({ name: 'propertyId' })
  property!: Property;

  @Column({ nullable: true })
  unitId!: number | null;

  @ManyToOne(() => Unit, { nullable: true, onDelete: 'SET NULL' })
  @JoinColumn({ name: 'unitId' })
  unit!: Unit | null;

  @Column({ nullable: true })
  leaseId!: number | null;

  @ManyToOne(() => Lease, { nullable: true, onDelete: 'SET NULL' })
  @JoinColumn({ name: 'leaseId' })
  lease!: Lease | null;

  @Column()
  originalName!: string;

  @Column()
  mimeType!: string;

  @Column({ type: 'bigint' })
  fileSize!: number;

  @Column({ type: 'enum', enum: DocumentStatus, default: DocumentStatus.READY })
  status!: DocumentStatus;

  @Column()
  uploadedById!: number;

  @ManyToOne(() => User, { onDelete: 'RESTRICT' })
  @JoinColumn({ name: 'uploadedById' })
  uploadedBy!: User;

  @CreateDateColumn()
  createdAt!: Date;

  @UpdateDateColumn()
  updatedAt!: Date;
}

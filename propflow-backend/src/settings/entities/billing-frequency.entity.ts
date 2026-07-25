import {
  Column,
  CreateDateColumn,
  Entity,
  Generated,
  PrimaryGeneratedColumn,
  UpdateDateColumn,
} from 'typeorm';

@Entity('billing_frequencies')
export class BillingFrequency {
  @PrimaryGeneratedColumn()
  id!: number;

  @Generated('uuid')
  @Column({ unique: true })
  uuid!: string;

  @Column({ unique: true })
  value!: string;

  @Column()
  label!: string;

  @Column({ default: true })
  isActive!: boolean;

  @Column({ default: 0 })
  sortOrder!: number;

  @CreateDateColumn()
  createdAt!: Date;

  @UpdateDateColumn()
  updatedAt!: Date;
}

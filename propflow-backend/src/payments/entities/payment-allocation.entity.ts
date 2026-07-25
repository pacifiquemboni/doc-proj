import {
  Column,
  CreateDateColumn,
  Entity,
  JoinColumn,
  ManyToOne,
  PrimaryGeneratedColumn,
} from 'typeorm';
import { Payment } from './payment.entity';
import { Invoice } from '../../invoices/entities/invoice.entity';

@Entity('payment_allocations')
export class PaymentAllocation {
  @PrimaryGeneratedColumn()
  id!: number;

  @Column()
  paymentId!: number;

  @ManyToOne(() => Payment, (p) => p.paymentAllocations, { onDelete: 'CASCADE' })
  @JoinColumn({ name: 'paymentId' })
  payment!: Payment;

  @Column()
  invoiceId!: number;

  @ManyToOne(() => Invoice, (i) => i.paymentAllocations, { onDelete: 'CASCADE' })
  @JoinColumn({ name: 'invoiceId' })
  invoice!: Invoice;

  @Column({ type: 'numeric', precision: 12, scale: 2 })
  allocatedAmount!: number;

  @CreateDateColumn()
  createdAt!: Date;
}

import { Module } from '@nestjs/common';
import { TypeOrmModule } from '@nestjs/typeorm';
import { Payment } from './entities/payment.entity';
import { PaymentAllocation } from './entities/payment-allocation.entity';
import { Invoice } from '../invoices/entities/invoice.entity';
import { PaymentsService } from './payments.service';
import { PaymentsController, TenantBalanceController } from './payments.controller';

@Module({
  imports: [TypeOrmModule.forFeature([Payment, PaymentAllocation, Invoice])],
  controllers: [PaymentsController, TenantBalanceController],
  providers: [PaymentsService],
  exports: [PaymentsService],
})
export class PaymentsModule {}

import { ApiProperty, ApiPropertyOptional } from '@nestjs/swagger';
import {
  IsDateString,
  IsEnum,
  IsInt,
  IsNotEmpty,
  IsNumber,
  IsOptional,
  IsString,
  Min,
} from 'class-validator';
import { Type } from 'class-transformer';
import { LeaseStatus, PaymentFrequency } from '../../common/enums';

export class CreateLeaseDto {
  @ApiProperty({ description: 'Unit ID to lease' })
  @Type(() => Number)
  @IsInt()
  unitId!: number;

  @ApiProperty({ description: 'Tenant user ID' })
  @Type(() => Number)
  @IsInt()
  tenantId!: number;

  @ApiProperty({ example: '2025-01-01' })
  @IsDateString()
  startDate!: string;

  @ApiProperty({ example: '2025-12-31' })
  @IsDateString()
  endDate!: string;

  @ApiProperty({ description: 'Agreed monthly rent amount' })
  @Type(() => Number)
  @IsNumber()
  @Min(0)
  rentAmount!: number;

  @ApiPropertyOptional({ default: 0 })
  @IsOptional()
  @Type(() => Number)
  @IsNumber()
  @Min(0)
  depositAmount?: number;

  @ApiPropertyOptional({ enum: PaymentFrequency, default: PaymentFrequency.MONTHLY })
  @IsOptional()
  @IsEnum(PaymentFrequency)
  paymentFrequency?: PaymentFrequency;

  @ApiPropertyOptional({ enum: LeaseStatus, default: LeaseStatus.PENDING })
  @IsOptional()
  @IsEnum(LeaseStatus)
  status?: LeaseStatus;

  @ApiPropertyOptional()
  @IsOptional()
  @IsString()
  notes?: string;
}

import { ApiPropertyOptional } from '@nestjs/swagger';
import { Type } from 'class-transformer';
import { IsDateString, IsEnum, IsInt, IsOptional, IsString } from 'class-validator';
import { PaymentMethod } from '../../common/enums';
import { PaginationQueryDto } from '../../common/dto/pagination-query.dto';

export class QueryPaymentsDto extends PaginationQueryDto {
  @ApiPropertyOptional({ description: 'Filter by tenant user ID' })
  @IsOptional()
  @Type(() => Number)
  @IsInt()
  tenantId?: number;

  @ApiPropertyOptional({ enum: PaymentMethod })
  @IsOptional()
  @IsEnum(PaymentMethod)
  method?: PaymentMethod;

  @ApiPropertyOptional({ description: 'Payment date from (YYYY-MM-DD)' })
  @IsOptional()
  @IsDateString()
  dateFrom?: string;

  @ApiPropertyOptional({ description: 'Payment date to (YYYY-MM-DD)' })
  @IsOptional()
  @IsDateString()
  dateTo?: string;

  @ApiPropertyOptional({ description: 'Sort by: paymentDate | amount | createdAt', default: 'paymentDate' })
  @IsOptional()
  @IsString()
  sortBy?: string = 'paymentDate';
}

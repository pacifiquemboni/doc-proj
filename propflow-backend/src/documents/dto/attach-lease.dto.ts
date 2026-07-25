import { ApiProperty } from '@nestjs/swagger';
import { Type } from 'class-transformer';
import { IsInt } from 'class-validator';

export class AttachLeaseDto {
  @ApiProperty({ description: 'Lease to attach this document to' })
  @Type(() => Number)
  @IsInt()
  leaseId!: number;
}

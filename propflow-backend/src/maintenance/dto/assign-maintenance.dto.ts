import { ApiProperty } from '@nestjs/swagger';
import { IsInt } from 'class-validator';
import { Type } from 'class-transformer';

export class AssignMaintenanceDto {
  @ApiProperty({ description: 'User ID of the maintenance staff to assign' })
  @Type(() => Number)
  @IsInt()
  assignedToId!: number;
}

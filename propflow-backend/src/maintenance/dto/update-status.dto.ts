import { ApiProperty, ApiPropertyOptional } from '@nestjs/swagger';
import { IsEnum, IsOptional, IsString } from 'class-validator';
import { MaintenanceStatus } from '../../common/enums';

export class UpdateStatusDto {
  @ApiProperty({ enum: MaintenanceStatus })
  @IsEnum(MaintenanceStatus)
  status!: MaintenanceStatus;

  @ApiPropertyOptional({ description: 'Optional notes about the status update' })
  @IsOptional()
  @IsString()
  notes?: string;
}

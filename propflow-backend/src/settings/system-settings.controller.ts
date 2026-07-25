import {
  Body,
  Controller,
  Delete,
  Get,
  HttpCode,
  HttpStatus,
  Param,
  ParseIntPipe,
  Patch,
  Post,
  Query,
  UseGuards,
} from '@nestjs/common';
import {
  ApiBearerAuth,
  ApiOperation,
  ApiQuery,
  ApiTags,
} from '@nestjs/swagger';
import { SystemSettingsService } from './system-settings.service';
import { CreateBillingFrequencyDto } from './dto/create-billing-frequency.dto';
import { UpdateBillingFrequencyDto } from './dto/update-billing-frequency.dto';
import { JwtAuthGuard } from '../auth/guards/jwt-auth.guard';
import { SuperAdminGuard } from '../common/guards/super-admin.guard';

@ApiTags('settings')
@ApiBearerAuth()
@UseGuards(JwtAuthGuard)
@Controller('settings')
export class SystemSettingsController {
  constructor(private readonly service: SystemSettingsService) {}

  // ── Read endpoints — any authenticated user ───────────────────────────────

  @Get('billing-frequencies')
  @ApiOperation({
    summary: 'List billing frequencies (active only by default)',
  })
  @ApiQuery({ name: 'includeInactive', type: Boolean, required: false })
  findAll(@Query('includeInactive') includeInactive?: string) {
    return this.service.findAll(includeInactive === 'true');
  }

  @Get('billing-frequencies/:id')
  @ApiOperation({ summary: 'Get a single billing frequency' })
  findOne(@Param('id', ParseIntPipe) id: number) {
    return this.service.findOne(id);
  }

  // ── Write endpoints — super admin only ───────────────────────────────────

  @Post('billing-frequencies')
  @UseGuards(SuperAdminGuard)
  @ApiOperation({ summary: 'Create a billing frequency (super admin)' })
  create(@Body() dto: CreateBillingFrequencyDto) {
    return this.service.create(dto);
  }

  @Patch('billing-frequencies/:id')
  @UseGuards(SuperAdminGuard)
  @ApiOperation({
    summary: 'Update label, isActive, or sortOrder (super admin)',
  })
  update(
    @Param('id', ParseIntPipe) id: number,
    @Body() dto: UpdateBillingFrequencyDto,
  ) {
    return this.service.update(id, dto);
  }

  @Patch('billing-frequencies/:id/toggle')
  @UseGuards(SuperAdminGuard)
  @ApiOperation({ summary: 'Toggle active/inactive (super admin)' })
  toggle(@Param('id', ParseIntPipe) id: number) {
    return this.service.toggle(id);
  }

  @Delete('billing-frequencies/:id')
  @UseGuards(SuperAdminGuard)
  @HttpCode(HttpStatus.NO_CONTENT)
  @ApiOperation({ summary: 'Delete a billing frequency (super admin)' })
  remove(@Param('id', ParseIntPipe) id: number) {
    return this.service.remove(id);
  }
}

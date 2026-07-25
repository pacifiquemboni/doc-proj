import {
  Controller,
  Get,
  Param,
  ParseIntPipe,
  Patch,
  Post,
  Query,
  UseGuards,
} from '@nestjs/common';
import { ApiBearerAuth, ApiOperation, ApiTags } from '@nestjs/swagger';
import { InvitationsService } from './invitations.service';
import { QueryAllInvitationsDto } from './dto/query-all-invitations.dto';
import { JwtAuthGuard } from '../auth/guards/jwt-auth.guard';
import { CurrentUser } from '../common/decorators/current-user.decorator';
import { User } from '../users/entities/user.entity';

@ApiTags('invitations')
@Controller('invitations')
export class InvitationsController {
  constructor(private readonly invitationsService: InvitationsService) {}

  // ── Public: preview invitation by token ───────────────────────────────────
  // Must be before /:id routes to avoid param capture
  @Get('preview/:token')
  @ApiOperation({
    summary:
      'Preview invitation details by token (public — no auth required). ' +
      'Returns org name, role, inviter name, expiry and whether the email already has an account.',
  })
  preview(@Param('token') token: string) {
    return this.invitationsService.preview(token);
  }

  // ── List all invitations ──────────────────────────────────────────────────
  @Get()
  @ApiBearerAuth()
  @UseGuards(JwtAuthGuard)
  @ApiOperation({
    summary:
      'List invitations. Super admin sees all (filter by organizationId optional). ' +
      'Org owner/manager is automatically scoped to their managed orgs. ' +
      'Filterable by status, role, date range; searchable by email; sortable.',
  })
  findAll(@Query() query: QueryAllInvitationsDto, @CurrentUser() user: User) {
    return this.invitationsService.findAll(query, user);
  }

  // ── My-org invitations (org OWNER / MANAGER) ──────────────────────────────
  @Get('my-orgs')
  @ApiBearerAuth()
  @UseGuards(JwtAuthGuard)
  @ApiOperation({
    summary:
      'Get invitations for all organizations the current user owns or manages. ' +
      'Narrow to a single org with ?organizationId=. ' +
      'Filterable by status, role, date range; searchable by email; sortable.',
  })
  findMyOrgInvitations(
    @Query() query: QueryAllInvitationsDto,
    @CurrentUser() user: User,
  ) {
    return this.invitationsService.findMyOrgInvitations(query, user);
  }

  // ── Resend an invitation ──────────────────────────────────────────────────
  @Post(':id/resend')
  @ApiBearerAuth()
  @UseGuards(JwtAuthGuard)
  @ApiOperation({
    summary:
      'Resend a pending invitation — generates a new token, extends expiry by 7 days, ' +
      'and re-sends the email. Super admin or org owner/manager only.',
  })
  resend(@Param('id', ParseIntPipe) id: number, @CurrentUser() user: User) {
    return this.invitationsService.resend(id, user);
  }

  // ── Revoke an invitation ──────────────────────────────────────────────────
  @Patch(':id/revoke')
  @ApiBearerAuth()
  @UseGuards(JwtAuthGuard)
  @ApiOperation({
    summary:
      'Revoke a pending invitation — marks it as expired so it can no longer be accepted. ' +
      'Super admin or org owner/manager only.',
  })
  revoke(@Param('id', ParseIntPipe) id: number, @CurrentUser() user: User) {
    return this.invitationsService.revoke(id, user);
  }
}

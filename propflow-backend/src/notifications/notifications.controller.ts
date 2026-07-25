import {
  Controller,
  Get,
  Param,
  ParseIntPipe,
  Patch,
  Query,
  UseGuards,
} from '@nestjs/common';
import { ApiBearerAuth, ApiOperation, ApiTags } from '@nestjs/swagger';
import { NotificationsService } from './notifications.service';
import { QueryNotificationsDto } from './dto/query-notifications.dto';
import { JwtAuthGuard } from '../auth/guards/jwt-auth.guard';
import { OrgMemberGuard } from '../common/guards/org-member.guard';
import { PermissionsGuard } from '../common/guards/permissions.guard';
import { CurrentUser } from '../common/decorators/current-user.decorator';
import { User } from '../users/entities/user.entity';

// Notifications are personal — any active org member may read their own.
// No @RequirePermission needed beyond org membership.

@ApiTags('notifications')
@ApiBearerAuth()
@UseGuards(JwtAuthGuard, OrgMemberGuard, PermissionsGuard)
@Controller('organizations/:orgId/notifications')
export class NotificationsController {
  constructor(private readonly notificationsService: NotificationsService) {}

  @Get()
  @ApiOperation({
    summary: "List current user's notifications — filterable by isRead, type",
  })
  findAll(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Query() query: QueryNotificationsDto,
    @CurrentUser() user: User,
  ) {
    return this.notificationsService.findAll(orgId, query, user);
  }

  @Patch(':notificationId/read')
  @ApiOperation({ summary: 'Mark a notification as read' })
  markRead(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('notificationId', ParseIntPipe) notificationId: number,
    @CurrentUser() user: User,
  ) {
    return this.notificationsService.markRead(orgId, notificationId, user);
  }

  @Patch('read-all')
  @ApiOperation({ summary: 'Mark all notifications as read' })
  markAllRead(
    @Param('orgId', ParseIntPipe) orgId: number,
    @CurrentUser() user: User,
  ) {
    return this.notificationsService.markAllRead(orgId, user);
  }
}

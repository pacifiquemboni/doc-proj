import { Injectable, NotFoundException } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { Notification } from './entities/notification.entity';
import { QueryNotificationsDto } from './dto/query-notifications.dto';
import { User } from '../users/entities/user.entity';
import { NotificationType } from '../common/enums';
import { SortOrder } from '../common/dto/pagination-query.dto';

@Injectable()
export class NotificationsService {
  constructor(
    @InjectRepository(Notification)
    private readonly notificationRepo: Repository<Notification>,
  ) {}

  async create(data: {
    organizationId: number;
    userId: number;
    type: NotificationType;
    title: string;
    message: string;
    relatedEntityType?: string;
    relatedEntityId?: number;
  }): Promise<Notification> {
    const notification = this.notificationRepo.create(data);
    return this.notificationRepo.save(notification);
  }

  async findAll(orgId: number, query: QueryNotificationsDto, user: User) {
    const {
      page = 1,
      limit = 20,
      isRead,
      type,
      sortBy = 'createdAt',
      sortOrder = SortOrder.DESC,
    } = query;

    const qb = this.notificationRepo
      .createQueryBuilder('notification')
      .where('notification.organizationId = :orgId', { orgId })
      .andWhere('notification.userId = :userId', { userId: user.id })
      .skip((page - 1) * limit)
      .take(limit)
      .orderBy(`notification.${sortBy}`, sortOrder);

    if (isRead !== undefined) qb.andWhere('notification.isRead = :isRead', { isRead });
    if (type) qb.andWhere('notification.type = :type', { type });

    const [items, total] = await qb.getManyAndCount();
    const unreadCount = await this.notificationRepo.count({
      where: { organizationId: orgId, userId: user.id, isRead: false },
    });

    return { data: items, total, page, limit, unreadCount };
  }

  async markRead(orgId: number, notificationId: number, user: User): Promise<Notification> {
    const notification = await this.notificationRepo.findOne({
      where: { id: notificationId, organizationId: orgId, userId: user.id },
    });
    if (!notification) throw new NotFoundException('Notification not found');
    notification.isRead = true;
    return this.notificationRepo.save(notification);
  }

  async markAllRead(orgId: number, user: User): Promise<{ updated: number }> {
    const result = await this.notificationRepo.update(
      { organizationId: orgId, userId: user.id, isRead: false },
      { isRead: true },
    );
    return { updated: result.affected ?? 0 };
  }
}

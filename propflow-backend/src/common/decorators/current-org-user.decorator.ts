import { createParamDecorator, ExecutionContext } from '@nestjs/common';
import { OrganizationUser } from '../../organization/entities/organization-user.entity';

export const CurrentOrgUser = createParamDecorator(
  (_data: unknown, ctx: ExecutionContext): OrganizationUser => {
    const request = ctx.switchToHttp().getRequest();
    return request.orgUser;
  },
);

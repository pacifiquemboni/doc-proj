---
name: project-propflow-backend
description: Amahumbezi PropFlow backend — NestJS property management SaaS. Core architecture, modules, and endpoint design decisions.
metadata:
  type: project
---

Full-stack property management ERP for landlords and property managers. NestJS + TypeORM + PostgreSQL. Built June 2026.

**Why:** Internal operations system (not a listing platform). Handles rent, leases, payments, maintenance.

**How to apply:** When making any feature additions, always check org isolation (organizationId scoping), RBAC guard chain, and pagination patterns.

## Architecture

```
Organization → OrganizationUsers (roles) → Properties → Units → Leases → Invoices → Payments/Allocations
                                                                         ↓
                                                               MaintenanceRequests
                                                               Notifications
```

## Modules built

All endpoints follow the pattern: `/organizations/:orgId/<resource>`

- `auth` — JWT login/register/refresh/forgot-reset password, invitation acceptance
- `organization` — CRUD, invite, suspend (super-admin controlled creation)
- `properties` — CRUD, activate/deactivate
- `units` — Nested under properties: `/properties/:propertyId/units`. Cross-org: `/units`
- `leases` — CRUD, terminate, renew. Auto-sets unit status to OCCUPIED/VACANT
- `invoices` — Manual create, auto-generate for active leases, mark-overdue batch
- `payments` — Record payment → auto-allocates to oldest unpaid invoices (ledger logic). Delete reverses allocations
- `maintenance` — Submit (tenant/manager), assign, update-status
- `notifications` — Per-user, mark-read, mark-all-read
- `reports` — dashboard, income, outstanding, occupancy (OWNER/MANAGER only)

## Key design decisions

- Tenant = User (not separate entity). OrgUserRole.TENANT gives access to own data only
- Payment allocation: oldest unpaid invoice first, supports partial payments
- OrgRolesGuard reads `user.organizationUsers` loaded by JWT strategy (fixed to include relations)
- Pagination base DTO: `PaginationQueryDto` (page, limit, search, sortOrder) — all list endpoints extend it
- Every GET has: pagination + search (ILIKE) + relevant enum/date filters + sortBy

## Migrations

1. `1778529751568-InitialSchema` — users, organizations, org_users, invitations, permissions
2. `1778529751569-PropertySchema` — properties, units, leases, invoices, payments, payment_allocations, maintenance_requests, notifications (with indexes)

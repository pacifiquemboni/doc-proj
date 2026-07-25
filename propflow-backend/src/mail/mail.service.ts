import { Injectable, Logger } from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import nodemailer from 'nodemailer';
import { OrgUserRole } from '../common/enums';

@Injectable()
export class MailService {
  private readonly transporter: nodemailer.Transporter;
  private readonly from: string;
  private readonly appUrl: string;
  private readonly logger = new Logger(MailService.name);

  constructor(private readonly config: ConfigService) {
    this.from = config.getOrThrow<string>('MAIL_FROM');
    this.appUrl = config.getOrThrow<string>('APP_URL');

    this.transporter = nodemailer.createTransport({
      host: config.getOrThrow<string>('MAIL_HOST'),
      port: config.get<number>('MAIL_PORT', 465),
      secure: config.get<string>('MAIL_SECURE') === 'true',
      auth: {
        user: config.getOrThrow<string>('MAIL_USER'),
        pass: config.getOrThrow<string>('MAIL_PASS'),
      },
    });
  }

  // ── Organization invitation ────────────────────────────────────────────────
  async sendInvitation(opts: {
    to: string;
    orgName: string;
    inviterName: string;
    role: OrgUserRole;
    token: string;
  }): Promise<void> {
    const roleLabel: Record<OrgUserRole, string> = {
      [OrgUserRole.OWNER]: 'Owner',
      [OrgUserRole.MANAGER]: 'Manager',
      [OrgUserRole.TENANT]: 'Tenant',
      [OrgUserRole.MAINTENANCE]: 'Maintenance Staff',
    };

    await this.send({
      to: opts.to,
      subject: `You've been invited to join ${opts.orgName} on PropFlow`,
      html: invitationTemplate({
        orgName: opts.orgName,
        inviterName: opts.inviterName,
        role: roleLabel[opts.role],
        token: opts.token,
        appUrl: this.appUrl,
      }),
    });
  }

  // ── Welcome email (new user created via invitation) ────────────────────────
  async sendWelcome(opts: {
    to: string;
    name: string;
    orgName: string;
  }): Promise<void> {
    await this.send({
      to: opts.to,
      subject: `Welcome to PropFlow — ${opts.orgName}`,
      html: welcomeTemplate({ ...opts, appUrl: this.appUrl }),
    });
  }

  // ── Password reset ─────────────────────────────────────────────────────────
  async sendPasswordReset(opts: {
    to: string;
    name: string;
    token: string;
  }): Promise<void> {
    await this.send({
      to: opts.to,
      subject: 'Reset your PropFlow password',
      html: passwordResetTemplate({ ...opts, appUrl: this.appUrl }),
    });
  }

  // ── Internal send ──────────────────────────────────────────────────────────
  private async send(opts: {
    to: string;
    subject: string;
    html: string;
  }): Promise<void> {
    try {
      await this.transporter.sendMail({
        from: this.from,
        to: opts.to,
        subject: opts.subject,
        html: opts.html,
      });
      this.logger.log(`Email sent → ${opts.to} | ${opts.subject}`);
    } catch (err) {
      this.logger.error(`Failed to send email to ${opts.to}: ${String(err)}`);
      throw err;
    }
  }
}

// ── Templates ─────────────────────────────────────────────────────────────────

function layout(title: string, body: string): string {
  return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>${title}</title>
  <style>
    body { margin:0; padding:0; background:#f4f6f8; font-family:'Segoe UI',Arial,sans-serif; }
    .wrapper { max-width:600px; margin:40px auto; background:#ffffff; border-radius:8px; overflow:hidden; box-shadow:0 2px 8px rgba(0,0,0,.08); }

    /* Header — dot grid via background, arcs via absolute SVG */
    .header {
      position:relative;
      background:#1535D0;
      background-image: radial-gradient(circle, rgba(255,255,255,.18) 1.4px, transparent 1.4px);
      background-size: 20px 20px;
      padding:32px 40px;
      text-align:center;
      overflow:hidden;
    }
    .header h1 { margin:0; color:#ffffff; font-size:24px; font-weight:700; letter-spacing:.5px; position:relative; z-index:1; }
    .header p  { margin:6px 0 0; color:#bfdbfe; font-size:13px; position:relative; z-index:1; }

    /* Arc strokes sit at the bottom of the header, purely decorative */
    .header-arcs {
      position:absolute;
      bottom:0; left:0;
      width:100%; height:100%;
      pointer-events:none;
    }

    /* Body */
    .body { padding:36px 40px; color:#374151; font-size:15px; line-height:1.6; }
    .body h2 { margin:0 0 12px; font-size:20px; color:#111827; }
    .body p { margin:0 0 16px; }
    .btn { display:inline-block; margin:8px 0 20px; padding:14px 32px; background:#1535D0; color:#ffffff !important; text-decoration:none; border-radius:6px; font-weight:600; font-size:15px; }
    .meta { background:#f9fafb; border-radius:6px; padding:16px 20px; margin:20px 0; font-size:13px; color:#6b7280; }
    .meta span { color:#111827; font-weight:600; }

    /* Footer */
    .footer { padding:20px 40px; text-align:center; font-size:12px; color:#9ca3af; border-top:1px solid #f3f4f6; }
  </style>
</head>
<body>
  <div class="wrapper">

    <div class="header">
      <!-- Arc stroke paths — same curves as the auth layout left panel -->
      <svg class="header-arcs" viewBox="0 0 700 120" preserveAspectRatio="xMidYMax meet" fill="none" aria-hidden="true">
        <path d="M -60 120 Q 180 10 420 60 Q 580 90 760 20"  stroke="rgba(255,255,255,0.18)" stroke-width="1.5" fill="none"/>
        <path d="M -60 120 Q 160 30 380 75 Q 540 100 760 35" stroke="rgba(255,255,255,0.10)" stroke-width="1"   fill="none"/>
        <path d="M -60 120 Q 140 50 340 90 Q 500 110 760 50" stroke="rgba(255,255,255,0.05)" stroke-width="1"   fill="none"/>
      </svg>

      <h1>PropFlow</h1>
      <p>Property Management Platform</p>
    </div>

    <div class="body">${body}</div>

    <div class="footer">
      &copy; ${new Date().getFullYear()} PropFlow. All rights reserved.<br/>
      If you didn't expect this email, you can safely ignore it.
    </div>

  </div>
</body>
</html>

`;
}

function invitationTemplate(d: {
  orgName: string;
  inviterName: string;
  role: string;
  token: string;
  appUrl: string;
}): string {
  return layout(
    `Invitation to join ${d.orgName}`,
    `<h2>You've been invited!</h2>
     <p>Hi there,</p>
     <p><strong>${d.inviterName}</strong> has invited you to join <strong>${d.orgName}</strong> on PropFlow as a <strong>${d.role}</strong>.</p>
     <div class="meta">
       <p style="margin:0"><strong>Organization:</strong> <span>${d.orgName}</span></p>
       <p style="margin:8px 0 0"><strong>Role:</strong> <span>${d.role}</span></p>
     </div>
     <p>Click the button below to accept the invitation. The link expires in <strong>7 days</strong>.</p>
     <a class="btn" href="${d.appUrl}/invite/${d.token}">Accept Invitation</a>
     <p style="font-size:13px;color:#6b7280;">Or copy this link manually:<br/><code style="background:#f3f4f6;padding:4px 8px;border-radius:4px;font-size:12px;">${d.appUrl}/invite/${d.token}</code></p>`,
  );
}

function welcomeTemplate(d: {
  name: string;
  orgName: string;
  appUrl: string;
}): string {
  return layout(
    'Welcome to PropFlow',
    `<h2>Welcome, ${d.name}!</h2>
     <p>Your account has been created and you're now a member of <strong>${d.orgName}</strong> on PropFlow.</p>
     <p>You can log in at any time using your email address and the password you set during the invitation process.</p>
     <a class="btn" href="${d.appUrl}/login">Go to PropFlow</a>`,
  );
}

function passwordResetTemplate(d: {
  name: string;
  token: string;
  appUrl: string;
}): string {
  return layout(
    'Reset your PropFlow password',
    `<h2>Password reset request</h2>
     <p>Hi ${d.name},</p>
     <p>We received a request to reset the password for your PropFlow account. Click the button below to choose a new password.</p>
     <a class="btn" href="${d.appUrl}/reset-password/${d.token}">Reset Password</a>
     <p style="font-size:13px;color:#6b7280;">This link expires in <strong>1 hour</strong>. If you didn't request a password reset, you can safely ignore this email.</p>`,
  );
}

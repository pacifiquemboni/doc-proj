import { Logger, ValidationPipe } from '@nestjs/common';
import { NestFactory } from '@nestjs/core';
import { DocumentBuilder, SwaggerModule } from '@nestjs/swagger';
import { MicroserviceOptions, Transport } from '@nestjs/microservices';

import { AppModule } from './app.module';

async function bootstrap() {
  const logger = new Logger('Bootstrap');
  const app = await NestFactory.create(AppModule);

  const kafkaBrokers = (process.env.KAFKA_BROKER_URL ?? 'localhost:9092').split(',');
  app.connectMicroservice<MicroserviceOptions>({
    transport: Transport.KAFKA,
    options: {
      client: {
        clientId: 'propflow-backend',
        brokers: kafkaBrokers,
      },
      consumer: {
        groupId: 'propflow-backend-consumer',
      },
    },
  });

  // CORS — open for all origins in development
  app.enableCors({
    origin: '*',
    methods: ['GET', 'HEAD', 'PUT', 'PATCH', 'POST', 'DELETE', 'OPTIONS'],
    allowedHeaders: ['Content-Type', 'Authorization', 'Accept'],
    credentials: false,
  });

  // Global prefix — all routes live under /api/v1
  app.setGlobalPrefix('api/v1');

  app.useGlobalPipes(
    new ValidationPipe({
      whitelist: true,
      transform: true,
      forbidNonWhitelisted: true,
    }),
  );

  // Swagger
  const swaggerConfig = new DocumentBuilder()
    .setTitle('PropFlow API')
    .setDescription('PropFlow property management platform API')
    .setVersion('1.0')
    .addBearerAuth()
    .build();
  const document = SwaggerModule.createDocument(app, swaggerConfig);
  SwaggerModule.setup('api/docs', app, document, {
    swaggerOptions: {
      persistAuthorization: true,
      docExpansion: 'none',
    },
  });

  await app.startAllMicroservices();

  const port = process.env.PORT ?? 3000;
  await app.listen(port);

  const dbUrl = process.env.DATABASE_URL ?? 'not set';
  const dbDisplay = dbUrl.replace(/:\/\/[^@]+@/, '://<credentials>@');
  logger.log(`Database : ${dbDisplay}`);
  logger.log(`App      : http://localhost:${port}/api/v1`);
  logger.log(`Swagger  : http://localhost:${port}/api/docs`);
  logger.log(`Kafka    : ${kafkaBrokers.join(',')} (group propflow-backend-consumer)`);
}
void bootstrap();

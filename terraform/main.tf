# Rupee Radar — Terraform skeleton (NOT APPLIED, NOT TESTED against real AWS)
#
# This deploys the dashboard as a Docker image on ECS Fargate behind an
# Application Load Balancer. It is a deployment sketch for the hackathon
# demo only: no AWS credentials exist in this environment, `terraform
# apply` has never been run, and the config has not been validated
# against a real AWS account. Do not apply it without reviewing the
# variables, the IAM roles, and the costs it would create first.

terraform {
  required_version = ">= 1.5.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

# --- Networking: use the default VPC to keep the skeleton small. ---
data "aws_vpc" "default" {
  default = true
}

data "aws_subnets" "default" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }
}

# --- Container image: built from the Dockerfile in this repo. ---
resource "aws_ecr_repository" "rupee_radar" {
  name                 = "rupee-radar"
  image_tag_mutability = "MUTABLE"
  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecs_cluster" "rupee_radar" {
  name = "rupee-radar"
}

resource "aws_cloudwatch_log_group" "rupee_radar" {
  name              = "/ecs/rupee-radar"
  retention_in_days = 7
}

resource "aws_iam_role" "ecs_task_execution" {
  name = "rupee-radar-ecs-execution"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "ecs_task_execution" {
  role       = aws_iam_role.ecs_task_execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

resource "aws_security_group" "alb" {
  name        = "rupee-radar-alb"
  description = "Allow HTTP to the Rupee Radar dashboard"
  vpc_id      = data.aws_vpc.default.id

  ingress {
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_security_group" "service" {
  name        = "rupee-radar-service"
  description = "Allow traffic from the ALB only"
  vpc_id      = data.aws_vpc.default.id

  ingress {
    from_port       = 8101
    to_port         = 8101
    protocol        = "tcp"
    security_groups = [aws_security_group.alb.id]
  }
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_lb" "rupee_radar" {
  name               = "rupee-radar"
  load_balancer_type = "application"
  subnets            = data.aws_subnets.default.ids
  security_groups    = [aws_security_group.alb.id]
}

resource "aws_lb_target_group" "rupee_radar" {
  name        = "rupee-radar"
  port        = 8101
  protocol    = "HTTP"
  target_type = "ip"
  vpc_id      = data.aws_vpc.default.id

  health_check {
    path = "/health"
  }
}

resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.rupee_radar.arn
  port              = 80
  protocol          = "HTTP"

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.rupee_radar.arn
  }
}

resource "aws_ecs_task_definition" "rupee_radar" {
  family                   = "rupee-radar"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "256"
  memory                   = "512"
  execution_role_arn       = aws_iam_role.ecs_task_execution.arn

  container_definitions = jsonencode([{
    name      = "rupee-radar"
    image     = "${aws_ecr_repository.rupee_radar.repository_url}:latest"
    essential = true
    portMappings = [{
      containerPort = 8101
      hostPort      = 8101
      protocol      = "tcp"
    }]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.rupee_radar.name
        awslogs-region        = var.aws_region
        awslogs-stream-prefix = "rupee-radar"
      }
    }
  }])
}

resource "aws_ecs_service" "rupee_radar" {
  name            = "rupee-radar"
  cluster         = aws_ecs_cluster.rupee_radar.id
  task_definition = aws_ecs_task_definition.rupee_radar.arn
  desired_count   = 1
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = data.aws_subnets.default.ids
    security_groups  = [aws_security_group.service.id]
    assign_public_ip = true
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.rupee_radar.arn
    container_name   = "rupee-radar"
    container_port   = 8101
  }
}

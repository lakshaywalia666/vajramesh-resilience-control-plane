locals {
  name = "vajramesh-${var.environment}"
  tags = {
    Project     = "VajraMesh"
    Owner       = var.owner
    Environment = var.environment
    ExpiresAt   = var.expires_at
    CostCenter  = "personal-lab"
    ManagedBy   = "terraform"
  }
}

data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"]

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

resource "aws_vpc" "this" {
  cidr_block           = "10.42.0.0/16"
  enable_dns_hostnames = true
  enable_dns_support   = true
  tags                 = { Name = local.name }
}

resource "aws_subnet" "this" {
  vpc_id                  = aws_vpc.this.id
  cidr_block              = "10.42.10.0/24"
  map_public_ip_on_launch = false
  tags                    = { Name = local.name }
}

resource "aws_internet_gateway" "this" {
  vpc_id = aws_vpc.this.id
  tags   = { Name = local.name }
}

resource "aws_route_table" "this" {
  vpc_id = aws_vpc.this.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.this.id
  }
  tags = { Name = local.name }
}

resource "aws_route_table_association" "this" {
  subnet_id      = aws_subnet.this.id
  route_table_id = aws_route_table.this.id
}

resource "aws_security_group" "node" {
  name_prefix = "${local.name}-"
  description = "Restricted SSH access to VajraMesh; K3s API is not public"
  vpc_id      = aws_vpc.this.id

  ingress {
    description = "SSH from operator"
    protocol    = "tcp"
    from_port   = 22
    to_port     = 22
    cidr_blocks = [var.allowed_ssh_cidr]
  }

  egress {
    description = "Package, image, and provider downloads"
    protocol    = "-1"
    from_port   = 0
    to_port     = 0
    cidr_blocks = ["0.0.0.0/0"]
  }

  lifecycle { create_before_destroy = true }
  tags = { Name = local.name }
}

resource "aws_key_pair" "operator" {
  key_name_prefix = "${local.name}-"
  public_key      = trimspace(var.ssh_public_key)
}

resource "aws_instance" "node" {
  ami                         = data.aws_ami.ubuntu.id
  instance_type               = var.instance_type
  subnet_id                   = aws_subnet.this.id
  associate_public_ip_address = true
  vpc_security_group_ids      = [aws_security_group.node.id]
  key_name                    = aws_key_pair.operator.key_name
  user_data_replace_on_change = true
  user_data = templatefile("${path.module}/../templates/k3s-cloud-init.yaml.tftpl", {
    node_name   = local.name
    k3s_version = var.k3s_version
  })

  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "required"
  }

  root_block_device {
    encrypted   = true
    volume_size = 24
    volume_type = "gp3"
  }

  lifecycle {
    precondition {
      condition     = var.confirm_costs
      error_message = "Set confirm_costs=true only after reviewing the plan, account eligibility, and budget."
    }
  }

  tags = { Name = local.name }
}

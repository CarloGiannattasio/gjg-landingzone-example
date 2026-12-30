output "account_name" {
  description = "AWS account name from the selected account config."
  value       = var.enable_aws ? local.aws_config.account_name : null
}

output "environment" {
  description = "Environment of the selected AWS account."
  value       = var.enable_aws ? local.aws_config.environment : null
}

output "business_unit" {
  description = "Business unit that owns the selected AWS account."
  value       = var.enable_aws ? local.aws_config.business_unit : null
}

output "region" {
  description = "AWS region from the selected account config."
  value       = var.enable_aws ? local.aws_config.region : null
}

output "vpc_id" {
  description = "ID of the account VPC."
  value       = var.enable_aws ? module.vpc[0].vpc_id : null
}

output "vpc_cidr" {
  description = "CIDR block of the account VPC."
  value       = var.enable_aws ? module.vpc[0].vpc_cidr : null
}

output "public_subnet_ids" {
  description = "IDs of the public subnets."
  value       = var.enable_aws ? module.vpc[0].public_subnet_ids : []
}

output "private_subnet_ids" {
  description = "IDs of the private subnets."
  value       = var.enable_aws ? module.vpc[0].private_subnet_ids : []
}

output "nat_gateway_count" {
  description = "Number of NAT gateways created for the selected T-shirt size."
  value       = var.enable_aws ? module.vpc[0].nat_gateway_count : 0
}

output "tshirt_size" {
  description = "T-shirt size applied to the account VPC."
  value       = var.enable_aws ? module.vpc[0].tshirt_size : null
}

output "iam_role_arns" {
  description = "Map of IAM role name to role ARN."
  value       = { for name, role in module.iam_roles : name => role.role_arn }
}

output "gcp_project_id" {
  description = "GCP project id from the selected project config (or override)."
  value       = var.enable_gcp ? local.gcp_project_id : null
}

output "gcp_environment" {
  description = "GCP environment from the selected project config."
  value       = var.enable_gcp ? local.gcp_config.environment : null
}

output "network_id" {
  description = "ID of the GCP VPC network."
  value       = var.enable_gcp ? module.gcp_vpc[0].network_id : null
}

output "network_name" {
  description = "Name of the GCP VPC network."
  value       = var.enable_gcp ? module.gcp_vpc[0].network_name : null
}

output "gcp_public_subnet_ids" {
  description = "IDs of the GCP public subnets."
  value       = var.enable_gcp ? module.gcp_vpc[0].public_subnet_ids : []
}

output "gcp_private_subnet_ids" {
  description = "IDs of the GCP private subnets."
  value       = var.enable_gcp ? module.gcp_vpc[0].private_subnet_ids : []
}

output "gcp_nat_gateway_count" {
  description = "Number of GCP NAT gateways created for the selected T-shirt size."
  value       = var.enable_gcp ? module.gcp_vpc[0].nat_gateway_count : 0
}

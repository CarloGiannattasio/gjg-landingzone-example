# Real AWS when aws_endpoint_url is null and enable_aws is true: region and
# default tags come from the account JSON, and credentials come from the
# default chain (GitHub OIDC in CI). A non-null URL is the local Moto plan
# path. When enable_aws is false (GCP-only sandbox apply), dummy local flags
# keep AWS provider init offline without touching AWS credentials.
locals {
  moto_endpoint     = var.aws_endpoint_url
  gcp_mock_endpoint = var.gcp_endpoint_url
  aws_offline_auth  = local.moto_endpoint != null || !var.enable_aws
  gcp_offline_auth  = local.gcp_mock_endpoint != null || !var.enable_gcp
}

provider "aws" {
  region = local.aws_config.region

  access_key                  = local.aws_offline_auth ? "testing" : null
  secret_key                  = local.aws_offline_auth ? "testing" : null
  skip_credentials_validation = local.aws_offline_auth ? true : null
  skip_metadata_api_check     = local.aws_offline_auth ? true : null
  skip_requesting_account_id  = local.aws_offline_auth ? true : null

  default_tags {
    tags = local.aws_config.mandatory_tags
  }

  # hashicorp/aws 6.70 endpoints block. CloudWatch Logs is `logs`
  # (`cloudwatchlogs` is an alias and must not be set as well). KMS covers
  # flow-log encryption. S3 is not used.
  dynamic "endpoints" {
    for_each = local.moto_endpoint != null ? [local.moto_endpoint] : []
    content {
      ec2  = endpoints.value
      iam  = endpoints.value
      sts  = endpoints.value
      logs = endpoints.value
      kms  = endpoints.value
    }
  }
}

# Real GCP when gcp_endpoint_url is null and enable_gcp is true: project and
# region come from the project JSON (or gcp_project_id_override), and
# credentials come from the environment (WIF or ADC in CI). A non-null URL is
# the local mock plan path. When enable_gcp is false (AWS-only sandbox apply),
# the dummy token avoids requiring GCP credentials.
provider "google" {
  project = local.gcp_project_id
  region  = local.gcp_config.region

  access_token = local.gcp_offline_auth ? "testing" : null

  # hashicorp/google has no single API host. compute_custom_endpoint replaces
  # the Compute base URL for networks, subnets, routers, and Cloud NAT.
  # Provider init still calls the Google userinfo endpoint on googleapis.com
  # and continues if that request fails. This field does not redirect that call.
  compute_custom_endpoint = local.gcp_mock_endpoint != null ? local.gcp_mock_endpoint : null
}

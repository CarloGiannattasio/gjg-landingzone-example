# config_path and gcp_config_path are paths relative to the root module
# directory. The module reads each file with
# file(abspath("${path.module}/${var.config_path}")).

variable "config_path" {
  description = "Path to one AWS account JSON file, relative to the root module directory."
  type        = string
  default     = "../config/aws/example/example-nonprod/example-nonprod.json"
}

variable "gcp_config_path" {
  description = "Path to one GCP project JSON file, relative to the root module directory. The Google provider and VPC module read this file."
  type        = string
  default     = "../config/gcp/example/example-prod/example-prod.json"
}

variable "enable_aws" {
  description = "Whether to provision AWS resources from config_path. Defaults to true so existing plans are unchanged; set to false for GCP-only sandbox applies."
  type        = bool
  default     = true
}

variable "enable_gcp" {
  description = "Whether to provision GCP resources from gcp_config_path. Defaults to true so existing plans are unchanged; set to false for AWS-only sandbox applies."
  type        = bool
  default     = true
}

variable "gcp_project_id_override" {
  description = "Optional GCP project ID override used during real sandbox applies when the target personal sandbox project differs from the generated config name."
  type        = string
  default     = null
}

variable "aws_endpoint_url" {
  description = "Base URL of one Moto server for every AWS service this stack calls. Null keeps the real AWS provider: no custom endpoints and no static keys. Set only for a local mock plan."
  type        = string
  default     = null
}

variable "gcp_endpoint_url" {
  description = "Base URL of one local Google API mock for every GCP service this stack calls. Null keeps the real Google provider: no custom endpoint and no static keys. Set only for a local mock plan."
  type        = string
  default     = null
}

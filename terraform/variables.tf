variable "api_token" {
  type      = string
  sensitive = true
}

variable "proxmox_endpoint" {
  type = string
}

variable "node_name" {
  type = string
}

variable "template_vm_id" {
  type = number
}

variable "datastore_id" {
  type = string
}

variable "bridge" {
  type = string
}

variable "vm_name" {
  type = string
}

variable "vm_ip" {
  type = string
}

variable "vm_ip_cidr" {
  type = string
}

variable "gateway" {
  type = string
}

variable "ssh_public_key" {
  type = string
}

variable "ssh_private_key_path" {
  type = string
}

variable "app_name" {
  type = string
}

variable "repository_url" {
  type = string
}

variable "branch" {
  type = string
}

variable "entrypoint" {
  type = string
}

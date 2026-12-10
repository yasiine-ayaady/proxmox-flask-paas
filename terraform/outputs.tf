output "vm_id" {
  value = proxmox_virtual_environment_vm.application.vm_id
}

output "application_url" {
  value = "http://${var.vm_ip}"
}

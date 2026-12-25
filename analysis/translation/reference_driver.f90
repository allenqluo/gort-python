! Validation-only driver: call the UNMODIFIED source module and export both columns.
! Original drivers export only one column and round to six decimal places.
program reference_driver
  use gort_lidar
  use, intrinsic :: ieee_arithmetic
  implicit none
  type(gort_input), pointer :: inputs(:)
  real, pointer :: height(:), G(:), gamma(:), fp(:), efp(:)
  real, pointer :: pgap(:,:), dpdz(:,:), wvfm(:,:)
  integer :: n, i
  character(len=2048) :: input_path, output_path
  call get_command_argument(1, input_path)
  call get_command_argument(2, output_path)
  open(10, file=trim(input_path), status='old')
  read(10, *) n
  allocate(inputs(n), G(n), gamma(n))
  do i=1,n
    read(10, *) inputs(i)
  end do
  close(10)
  if (n == 1) then
    call run_gort(inputs(1), height, G(1), gamma(1), fp, efp, pgap, dpdz, wvfm)
    ! Do not read uninitialized legacy memory. Mark the unassigned row explicitly.
    wvfm(size(height),:) = ieee_value(0.0, ieee_quiet_nan)
  else
    call run_gort(inputs, height, G, gamma, fp, efp, pgap, dpdz, wvfm)
  endif
  open(20, file=trim(output_path), status='replace')
  write(20,'(2(I0,1X))') size(height), n
  write(20,'(*(ES26.17E3,1X))') G
  write(20,'(*(ES26.17E3,1X))') gamma
  do i=1,size(height)
    write(20,'(*(ES26.17E3,1X))') height(i), fp(i), efp(i), pgap(i,:), dpdz(i,:), wvfm(i,:)
  end do
  close(20)
end program reference_driver

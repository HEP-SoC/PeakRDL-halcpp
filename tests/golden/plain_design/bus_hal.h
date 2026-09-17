// Generated with PeakRD-halcpp : https://github.com/Risto97/PeakRDL-halcpp
#ifndef __BUS_HAL_H_
#define __BUS_HAL_H_

#include <stdint.h>
#include "include/halcpp_base.h"

#if defined(__clang__)
#pragma clang diagnostic ignored "-Wundefined-var-template"
#endif

#include "leaf_a_hal.h"
#include "leaf_b_hal.h"


template <uint32_t BASE, typename PARENT_TYPE>
class BUS_HAL : public AddrmapNode<BASE, PARENT_TYPE>
{
public:
    using TYPE = BUS_HAL<BASE, PARENT_TYPE>;

    static LEAF_A_HAL<0x0, TYPE> a;
    static LEAF_B_HAL<0x2000, TYPE> b;
};

#endif // !__BUS_HAL_H_
